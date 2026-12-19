"""Точка входа в приложение."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Dispatcher
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import SimpleEventIsolation

from video_comment_bot.bot.commands import set_commands
from video_comment_bot.bot.downloads import create_bot
from video_comment_bot.bot.handlers import router
from video_comment_bot.config import Settings


async def main() -> None:
    """Инициализирует и запускает Telegram-бота."""
    try:
        settings = Settings()
        token = settings.require_bot_token()
        settings.require_api_key()
    except ValueError as error:
        raise SystemExit(str(error)) from error

    dispatcher = Dispatcher(events_isolation=SimpleEventIsolation())

    dispatcher.include_router(router)

    async with create_bot(token, local=settings.use_local_bot_api) as bot:
        try:
            await set_commands(bot)
        except TelegramAPIError:
            raise SystemExit(
                "Не удалось подключиться к Telegram. Проверь токен и доступность Bot API."
            ) from None

        print("Telegram-бот запущен")

        Path("temp").mkdir(exist_ok=True)

        with TemporaryDirectory(dir="temp") as directory:
            await dispatcher.start_polling(
                bot,
                close_bot_session=False,
                video_directory=Path(directory),
            )


if __name__ == "__main__":
    asyncio.run(main())
