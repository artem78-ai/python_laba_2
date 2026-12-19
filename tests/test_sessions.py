"""Проверки срока действия и независимости сессий Telegram-бота."""

from pathlib import Path
from time import monotonic
from unittest.mock import AsyncMock

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import Update

from video_comment_bot.analysis.models import VideoAnalysis
from video_comment_bot.bot.sessions import (
    SESSION_TIMEOUT,
    SessionActivityMiddleware,
    cleanup_expired_sessions,
)
from video_comment_bot.bot.states import VideoStates


async def test_cleanup_expired_sessions(tmp_path: Path) -> None:
    """Удаляет только просроченную неактивную копию и её состояние."""
    storage = MemoryStorage()
    isolation = SimpleEventIsolation()
    directory = tmp_path / "bot"
    directory.mkdir()
    now = monotonic()
    expired = now - SESSION_TIMEOUT - 1

    async def session(
        user: int, path: Path, activity: float, *, processing: bool = False
    ) -> FSMContext:
        path.touch()
        state = FSMContext(storage, StorageKey(bot_id=1, chat_id=user, user_id=user))
        await state.set_state(
            VideoStates.processing if processing else VideoStates.waiting_for_style
        )
        await state.update_data(
            video_path=str(path),
            last_activity=activity,
            analysis=VideoAnalysis(visual="Описание видео"),
        )
        return state

    old_path = directory / "old.mp4"
    active_path = directory / "active.mp4"
    processing_path = directory / "processing.mp4"
    telegram_path = tmp_path / "telegram.mp4"
    old = await session(1, old_path, expired)
    active = await session(2, active_path, now)
    processing = await session(3, processing_path, expired, processing=True)
    external = await session(4, telegram_path, expired)

    await cleanup_expired_sessions(storage, isolation, directory)

    assert not old_path.exists()
    assert await old.get_state() is None
    assert await old.get_data() == {}
    assert active_path.exists()
    assert (await active.get_data())["analysis"] is not None
    assert processing_path.exists()
    assert await processing.get_state() == VideoStates.processing.state
    assert telegram_path.exists()
    assert await external.get_data() == {}


async def test_expired_session_before_update(tmp_path: Path) -> None:
    """Сбрасывает состояние перед обработкой сообщения после 30 минут простоя."""
    video = tmp_path / "video.mp4"
    video.touch()
    state = FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=2, user_id=3))
    await state.set_state(VideoStates.waiting_for_timestamp)
    await state.update_data(
        video_path=str(video), last_activity=monotonic() - SESSION_TIMEOUT
    )
    data = {"state": state, "raw_state": VideoStates.waiting_for_timestamp.state}
    handler = AsyncMock()

    await SessionActivityMiddleware(tmp_path)(handler, Update(update_id=1), data)

    assert not video.exists()
    assert data["raw_state"] is None
    assert await state.get_data() == {}
    handler.assert_awaited_once()
