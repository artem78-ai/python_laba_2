"""Расчёт временных границ видеофрагментов."""

from math import isfinite


def calculate_fragment_bounds(
    timestamp: int,
    duration: float,
    *,
    context_seconds: float = 5.0,
) -> tuple[float, float]:
    """Рассчитать границы видеофрагмента вокруг временной метки.

    Args:
        timestamp: Временная метка в секундах от начала видео.
        duration: Полная длительность видео в секундах.
        context_seconds: Длительность контекста с каждой стороны метки.

    Returns:
        Кортеж из времени начала и конца фрагмента в секундах.

    Raises:
        ValueError: Если длительность, временная метка или размер
            контекста имеют недопустимое значение.
    """
    validate_timestamp(timestamp, duration)

    if not isfinite(context_seconds) or context_seconds <= 0:
        raise ValueError("Размер контекста должен быть положительным.")

    start = max(0.0, timestamp - context_seconds)
    end = min(duration, timestamp + context_seconds)

    return start, end


def parse_timestamp(value: str) -> int:
    """Преобразовать временную метку в секунды.

    Поддерживаемые форматы: секунды, ММ:СС и ЧЧ:ММ:СС.

    Args:
        value: Временная метка в текстовом формате.

    Returns:
        Количество секунд от начала видео.

    Raises:
        ValueError: Если формат временной метки некорректен.
    """
    parts = value.strip().split(":")

    if not 1 <= len(parts) <= 3:
        raise ValueError("Используйте формат СС, ММ:СС или ЧЧ:ММ:СС.")

    if not all(part.isascii() and part.isdecimal() for part in parts):
        raise ValueError("Временная метка должна содержать только цифры и двоеточия.")

    if any(len(part) != 2 or int(part) >= 60 for part in parts[1:]):
        raise ValueError("Минуты и секунды после двоеточия должны быть от 00 до 59.")

    total_seconds = 0

    for part in parts:
        total_seconds = total_seconds * 60 + int(part)

    return total_seconds


def validate_timestamp(timestamp: int, duration: float) -> None:
    """Проверить, что временная метка находится в границах видео."""
    if not isfinite(duration) or duration <= 0:
        raise ValueError("Длительность видео должна быть положительной.")

    if not 0 <= timestamp < duration:
        raise ValueError("Временная метка выходит за границы видео.")
