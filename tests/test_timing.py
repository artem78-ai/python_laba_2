"""Модульные тесты расчёта временных границ видеофрагментов."""

import pytest

from video_comment_bot.timing import calculate_fragment_bounds


@pytest.mark.parametrize(
    ("timestamp", "duration", "expected"),
    [
        (83, 180.0, (78.0, 88.0)),
        (2, 180.0, (0.0, 7.0)),
        (178, 180.0, (173.0, 180.0)),
        (0, 180.0, (0.0, 5.0)),
        (2, 4.0, (0.0, 4.0)),
    ],
)
def test_calculate_fragment_bounds(
    timestamp: int,
    duration: float,
    expected: tuple[float, float],
) -> None:
    """Проверить расчёт границ для различных временных меток."""
    result = calculate_fragment_bounds(timestamp, duration)

    assert result == expected


def test_custom_context() -> None:
    """Проверить расчёт границ с изменённым размером контекста."""
    result = calculate_fragment_bounds(83, 180.0, context_seconds=10.0)

    assert result == (73.0, 93.0)


@pytest.mark.parametrize("timestamp", [-1, 180, 200])
def test_invalid_timestamp(timestamp: int) -> None:
    """Проверить обработку недопустимых временных меток."""
    with pytest.raises(ValueError, match="Временная метка"):
        calculate_fragment_bounds(timestamp, 180.0)


@pytest.mark.parametrize(
    "duration",
    [0.0, -1.0, float("inf"), float("-inf"), float("nan")],
)
def test_invalid_duration(duration: float) -> None:
    """Проверить обработку недопустимой длительности видео."""
    with pytest.raises(ValueError, match="Длительность видео"):
        calculate_fragment_bounds(10, duration)


@pytest.mark.parametrize(
    "context_seconds",
    [0.0, -1.0, float("inf"), float("-inf"), float("nan")],
)
def test_invalid_context(context_seconds: float) -> None:
    """Проверить обработку недопустимого размера контекста."""
    with pytest.raises(ValueError, match="Размер контекста"):
        calculate_fragment_bounds(10, 180.0, context_seconds=context_seconds)
