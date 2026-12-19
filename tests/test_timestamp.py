"""Тесты преобразования и валидации таймингов."""

import pytest

from video_comment_bot.timing import (
    parse_timestamp,
    validate_timestamp,
)


def test_parse_minutes_and_seconds() -> None:
    """Проверяет преобразование минут и секунд."""
    assert parse_timestamp("01:25") == 85


def test_parse_hours() -> None:
    """Проверяет преобразование тайминга с часами."""
    assert parse_timestamp("01:05:20") == 3920


def test_parse_seconds() -> None:
    """Проверяет ввод времени в секундах."""
    assert parse_timestamp("83") == 83


@pytest.mark.parametrize("value", ["abc", "00:75", "-01:20", "1:60:00"])
def test_invalid_timestamp(value: str) -> None:
    """Проверяет обработку некорректного формата."""
    with pytest.raises(ValueError):
        parse_timestamp(value)


def test_valid_timestamp() -> None:
    """Проверяет допустимый тайминг."""
    validate_timestamp(0, 11)
    validate_timestamp(10, 11)


@pytest.mark.parametrize("timestamp", [-1, 11, 12])
def test_out_of_bounds_timestamp(timestamp: int) -> None:
    """Проверяет выход тайминга за границы видео."""
    with pytest.raises(ValueError):
        validate_timestamp(timestamp, 11)
