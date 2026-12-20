"""Тесты генерации и отправки комментариев Telegram-ботом."""

import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Message, Video

from video_comment_bot.analysis.models import VideoAnalysis
from video_comment_bot.bot import handlers
from video_comment_bot.bot.states import VideoStates
from video_comment_bot.generation.comments import GeminiCommentGenerator
from video_comment_bot.generation.styles import CommentStyle


@pytest.fixture
def state(monkeypatch: pytest.MonkeyPatch) -> FSMContext:
    """Изолировать диалог и настройки Gemini от пользовательского окружения."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    return FSMContext(
        storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=2, user_id=3)
    )


async def test_send_comments(
    monkeypatch: pytest.MonkeyPatch, state: FSMContext, caplog: pytest.LogCaptureFixture
) -> None:
    """При смене стиля повторно использовать анализ выбранного момента."""
    caplog.set_level(logging.INFO, logger="video_comment_bot")
    message = AsyncMock(spec=Message)
    message.answer = AsyncMock()
    message.answer.return_value.message_id = 123
    video_path = Path("video.mp4")
    analysis = VideoAnalysis(visual="Кот прыгает с дивана")
    analyze = AsyncMock(return_value=analysis)
    comments = ["Первый комментарий", "Второй комментарий", "Третий комментарий"]
    generate = AsyncMock(return_value=comments)
    monkeypatch.setattr(handlers, "analyze_moment", analyze)
    monkeypatch.setattr(GeminiCommentGenerator, "generate", generate)

    for style in (CommentStyle.FUNNY, CommentStyle.IRONIC):
        await handlers.send_comments(message, state, video_path, 83, style)
        generate.assert_awaited_with(analysis, style=style)
        data = await state.get_data()
        assert data["style"] == style.value
        assert data["timestamp"] == 83
        assert data["result_message_id"] == 123

    analyze.assert_awaited_once_with(video_path, 83, analyzer=ANY)
    assert generate.await_count == 2
    response = message.answer.await_args_list[-1].args[0]
    assert "01:23" in response
    assert all(comment in response for comment in comments)
    assert caplog.text.count("Использован сохранённый анализ") == 1
    assert caplog.text.count("Отправлено комментариев — 3") == 2
    assert analysis.visual not in caplog.text
    assert all(comment not in caplog.text for comment in comments)


async def test_generation_error(
    monkeypatch: pytest.MonkeyPatch, state: FSMContext
) -> None:
    """При ошибке Gemini предложить повторить выбор стиля."""
    message = AsyncMock(spec=Message)
    message.answer = AsyncMock()
    message.answer.return_value.message_id = 124
    analyze = AsyncMock(side_effect=RuntimeError("Ошибка Gemini API"))
    monkeypatch.setattr(handlers, "analyze_moment", analyze)

    await handlers.send_comments(
        message, state, Path("video.mp4"), 10, CommentStyle.MIXED
    )

    assert "Не удалось выполнить анализ" in message.answer.await_args_list[1].args[0]
    assert await state.get_state() == VideoStates.waiting_for_style.state
    assert (await state.get_data())["style_message_id"] == 124


async def test_video_conversation(
    monkeypatch: pytest.MonkeyPatch, state: FSMContext, tmp_path: Path
) -> None:
    """Проверяет смену стиля, тайминга, видео и устаревшие кнопки."""
    identifiers = iter(range(1, 100))
    answer = AsyncMock(
        side_effect=lambda *a, **kw: SimpleNamespace(message_id=next(identifiers))
    )
    message = AsyncMock(spec=Message)
    message.answer = answer
    message.video = Video(
        file_id="file", file_unique_id="uid", width=16, height=16, duration=100
    )

    async def download(bot: object, video: object, destination: Path) -> float:
        destination.touch()
        return 100.0

    monkeypatch.setattr(handlers, "download_video", download)
    analyze = AsyncMock(return_value=VideoAnalysis(visual="Видео"))
    generate = AsyncMock(return_value=["Комментарий"])
    monkeypatch.setattr(handlers, "analyze_moment", analyze)
    monkeypatch.setattr(GeminiCommentGenerator, "generate", generate)

    async def callback(payload: str, message_id: int) -> AsyncMock:
        query = AsyncMock(spec=CallbackQuery)
        query.answer = AsyncMock()
        query.data = payload
        query.message = AsyncMock(spec=Message)
        query.message.message_id = message_id
        query.message.answer = answer
        return query

    await handlers.video_handler(message, AsyncMock(), state, tmp_path)
    initial = await state.get_data()
    first_path = Path(initial["video_path"])
    message.text = "999"
    await handlers.timestamp_handler(message, state)
    assert await state.get_state() == VideoStates.waiting_for_timestamp.state
    message.text = "83"
    await handlers.timestamp_handler(message, state)
    style_id = (await state.get_data())["style_message_id"]
    await handlers.style_callback(await callback("style:funny", style_id), state)
    result_id = (await state.get_data())["result_message_id"]

    await handlers.comments_callback(await callback("regenerate", result_id), state)
    assert analyze.await_count == 1
    latest_id = (await state.get_data())["result_message_id"]
    stale = await callback("regenerate", result_id)
    await handlers.comments_callback(stale, state)
    stale.answer.assert_awaited_once_with("Эти кнопки больше неактуальны.")

    await handlers.comments_callback(await callback("change_style", latest_id), state)
    style_id = (await state.get_data())["style_message_id"]
    await handlers.style_callback(await callback("style:ironic", style_id), state)
    assert analyze.await_count == 1
    assert generate.await_count == 3

    latest_id = (await state.get_data())["result_message_id"]
    await handlers.comments_callback(await callback("new_timestamp", latest_id), state)
    assert (await state.get_data())["analysis"] is None
    message.text = "00:10"
    await handlers.timestamp_handler(message, state)
    style_id = (await state.get_data())["style_message_id"]
    await handlers.style_callback(await callback("style:mixed", style_id), state)
    assert analyze.await_count == 2

    latest_id = (await state.get_data())["result_message_id"]
    await handlers.comments_callback(await callback("new_video", latest_id), state)
    assert not first_path.exists()
    await handlers.video_handler(message, AsyncMock(), state, tmp_path)
    new_path = Path((await state.get_data())["video_path"])
    assert new_path.exists()
    await handlers.cancel_handler(message, state)
    assert not new_path.exists()
    assert await state.get_data() == {}
