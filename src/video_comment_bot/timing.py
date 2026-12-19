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
    if not isfinite(duration) or duration <= 0:
        raise ValueError("Длительность видео должна быть положительной.")

    if timestamp < 0 or timestamp >= duration:
        raise ValueError("Временная метка выходит за границы видео.")

    if not isfinite(context_seconds) or context_seconds <= 0:
        raise ValueError("Размер контекста должен быть положительным.")

    start = max(0.0, timestamp - context_seconds)
    end = min(duration, timestamp + context_seconds)

    return start, end
