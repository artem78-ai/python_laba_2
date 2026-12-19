"""Клавиатуры Telegram-бота."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def comments_keyboard() -> InlineKeyboardMarkup:
    """Создаёт клавиатуру для работы с комментариями."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔄 Сгенерировать ещё",
                    callback_data="regenerate",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🕐 Другой тайминг",
                    callback_data="new_timestamp",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📹 Новое видео",
                    callback_data="new_video",
                )
            ],
        ]
    )
