"""Точка входа в приложение."""

import asyncio
import logging
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Dispatcher
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation

from video_comment_bot.bot.commands import set_commands
from video_comment_bot.bot.downloads import create_bot
from video_comment_bot.bot.handlers import router
from video_comment_bot.bot.sessions import (
    SessionActivityMiddleware,
    session_cleanup_loop,
)
from video_comment_bot.config import Settings
from video_comment_bot.processing_log import configure_logging

logger = logging.getLogger(__package__)


async def main() -> None:
    """Инициализирует и запускает Telegram-бота."""
    configure_logging()
    try:
        settings = Settings()
        token = settings.require_bot_token()
        settings.require_api_key()
    except ValueError as error:
        raise SystemExit(str(error)) from error

    storage = MemoryStorage()
    isolation = SimpleEventIsolation()
    dispatcher = Dispatcher(storage=storage, events_isolation=isolation)

    dispatcher.include_router(router)

    async with create_bot(token, local=settings.use_local_bot_api) as bot:
        try:
            await set_commands(bot)
        except TelegramAPIError:
            raise SystemExit(
                "Не удалось подключиться к Telegram. Проверь токен и доступность Bot API."
            ) from None

        logger.info(
            "Telegram-бот запущен, Bot API — %s",
            "локальный" if settings.use_local_bot_api else "облачный",
        )

        Path("temp").mkdir(exist_ok=True)

        with TemporaryDirectory(dir="temp") as directory:
            video_directory = Path(directory)
            dispatcher.update.outer_middleware(
                SessionActivityMiddleware(video_directory)
            )
            cleanup = asyncio.create_task(
                session_cleanup_loop(storage, isolation, video_directory)
            )
            try:
                await dispatcher.start_polling(
                    bot,
                    close_bot_session=False,
                    video_directory=video_directory,
                )
            finally:
                cleanup.cancel()
                with suppress(asyncio.CancelledError):
                    await cleanup


if __name__ == "__main__":
    asyncio.run(main())
