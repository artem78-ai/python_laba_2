"""Настройка меню команд Telegram-бота."""

from aiogram import Bot
from aiogram.types import BotCommand


async def set_commands(bot: Bot) -> None:
    """Регистрирует доступные команды бота."""
    commands = [
        BotCommand(command="start", description="Запустить бота"),
        BotCommand(command="help", description="Инструкция"),
        BotCommand(command="cancel", description="Отменить операцию"),
    ]

    await bot.set_my_commands(commands)
