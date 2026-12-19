"""Доступные стили генерации комментариев."""

from enum import StrEnum


class CommentStyle(StrEnum):
    """Перечисление поддерживаемых стилей комментариев."""

    FUNNY = "funny"
    SARCASTIC = "sarcastic"
    SUPPORTIVE = "supportive"
    IRONIC = "ironic"
    NEUTRAL = "neutral"
    MIXED = "mixed"


STYLE_DESCRIPTIONS: dict[CommentStyle, str] = {
    CommentStyle.FUNNY: "Весёлые и забавные комментарии с уместным юмором.",
    CommentStyle.SARCASTIC: "Остроумные саркастические комментарии.",
    CommentStyle.SUPPORTIVE: "Добрые и поддерживающие комментарии.",
    CommentStyle.IRONIC: "Комментарии с тонкой иронией.",
    CommentStyle.NEUTRAL: "Естественные нейтральные комментарии по существу.",
    CommentStyle.MIXED: "Разнообразные комментарии в разных стилях.",
}
