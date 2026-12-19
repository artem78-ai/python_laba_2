"""Учёт активности и очистка истёкших пользовательских сессий."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from time import monotonic
from typing import Any

from aiogram import BaseMiddleware
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import TelegramObject

from video_comment_bot.bot.states import VideoStates

SESSION_TIMEOUT = 30 * 60
CLEANUP_INTERVAL = 30


async def expire_session(state: FSMContext, video_directory: Path) -> bool:
    """Очистить истёкшую сессию, если она не обрабатывает видео."""
    data = await state.get_data()
    last_activity = data.get("last_activity")
    video_path = data.get("video_path")
    if (
        not isinstance(video_path, str)
        or not isinstance(last_activity, (int, float))
        or monotonic() - last_activity < SESSION_TIMEOUT
        or await state.get_state() == VideoStates.processing.state
    ):
        return False

    path = Path(video_path)
    if path.parent.resolve() == video_directory.resolve():
        path.unlink(missing_ok=True)
    await state.clear()
    return True


class SessionActivityMiddleware(BaseMiddleware):
    """Обновляет время активности в рамках блокировки FSM пользователя."""

    def __init__(self, video_directory: Path) -> None:
        self.video_directory = video_directory

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        state = data.get("state")
        if not isinstance(state, FSMContext):
            return await handler(event, data)

        if await expire_session(state, self.video_directory):
            data["raw_state"] = None

        if (await state.get_data()).get("video_path"):
            await state.update_data(last_activity=monotonic())
        try:
            return await handler(event, data)
        finally:
            if (await state.get_data()).get("video_path"):
                await state.update_data(last_activity=monotonic())


async def cleanup_expired_sessions(
    storage: MemoryStorage,
    isolation: SimpleEventIsolation,
    video_directory: Path,
) -> None:
    """Проверить неактивные сессии с той же блокировкой, что у обработчиков."""
    for key, record in list(storage.storage.items()):
        last_activity = record.data.get("last_activity")
        if (
            not isinstance(last_activity, (int, float))
            or monotonic() - last_activity < SESSION_TIMEOUT
            or record.state == VideoStates.processing.state
        ):
            continue
        async with isolation.lock(key):
            try:
                await expire_session(
                    FSMContext(storage=storage, key=key), video_directory
                )
            except OSError:
                # Повторить удаление при следующей проверке, если файл занят.
                continue


async def session_cleanup_loop(
    storage: MemoryStorage,
    isolation: SimpleEventIsolation,
    video_directory: Path,
) -> None:
    """Периодически очищает сессии в течение работы бота."""
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL)
        await cleanup_expired_sessions(storage, isolation, video_directory)
