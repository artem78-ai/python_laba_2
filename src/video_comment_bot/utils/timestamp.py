"""Преобразование и валидация таймингов видео."""

import re


def parse_timestamp(value: str) -> int:
    """Преобразует тайминг в количество секунд."""
    value = value.strip()

    if not re.fullmatch(r"(?:[0-9]{2}:)?[0-9]{2}:[0-9]{2}", value):
        raise ValueError("Используй формат ММ:СС или ЧЧ:ММ:СС.")

    parts = value.split(":")

    minutes = int(parts[-2])
    seconds = int(parts[-1])
    hours = int(parts[0]) if len(parts) == 3 else 0

    if minutes >= 60 or seconds >= 60:
        raise ValueError("Минуты и секунды должны быть меньше 60.")

    return hours * 3600 + minutes * 60 + seconds


def validate_timestamp(timestamp: int, duration: float) -> None:
    """Проверяет соответствие тайминга продолжительности видео."""
    if not 0 <= timestamp < duration:
        raise ValueError("Указанный тайминг выходит за пределы видео.")
