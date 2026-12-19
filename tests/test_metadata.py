"""Тесты получения метаданных видеофайлов."""

import subprocess
from pathlib import Path

import pytest

from video_comment_bot.metadata import get_video_metadata


def test_video_metadata(tmp_path: Path) -> None:
    """Проверить получение метаданных настоящего видеофайла."""
    video_path = tmp_path / "test.mp4"

    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:r=10:d=2",
            "-c:v",
            "mpeg4",
            str(video_path),
        ],
        check=True,
        timeout=30,
    )

    metadata = get_video_metadata(video_path)

    assert metadata.width == 320
    assert metadata.height == 240
    assert metadata.duration == pytest.approx(2.0, abs=0.1)


def test_missing_video(tmp_path: Path) -> None:
    """Проверить обработку отсутствующего файла."""
    video_path = tmp_path / "missing.mp4"

    with pytest.raises(FileNotFoundError, match="Видеофайл не найден"):
        get_video_metadata(video_path)


def test_invalid_video(tmp_path: Path) -> None:
    """Проверить обработку повреждённого видеофайла."""
    video_path = tmp_path / "invalid.mp4"
    video_path.write_text("Некорректное видео", encoding="utf-8")

    with pytest.raises(ValueError, match="Не удалось прочитать"):
        get_video_metadata(video_path)
