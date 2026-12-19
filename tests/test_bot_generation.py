"""Тесты генерации и отправки комментариев Telegram-ботом."""

from pathlib import Path
from unittest.mock import ANY, AsyncMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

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
    monkeypatch: pytest.MonkeyPatch, state: FSMContext
) -> None:
    """При смене стиля повторно использовать анализ выбранного момента."""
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
