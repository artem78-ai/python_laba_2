"""Клавиатуры Telegram-бота."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from video_comment_bot.generation.styles import CommentStyle


def style_keyboard() -> InlineKeyboardMarkup:
    """Создаёт клавиатуру выбора стиля комментариев."""
    styles = {
        CommentStyle.FUNNY: "😂 Смешной",
        CommentStyle.SARCASTIC: "💀 Саркастический",
        CommentStyle.SUPPORTIVE: "🤝 Поддерживающий",
        CommentStyle.IRONIC: "🧠 Ироничный",
        CommentStyle.NEUTRAL: "💬 Нейтральный",
        CommentStyle.MIXED: "🎲 Смешанный",
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label, callback_data=f"style:{style.value}")]
            for style, label in styles.items()
        ]
    )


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
                    text="🎭 Изменить стиль",
                    callback_data="change_style",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⏱️ Другой тайминг",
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
