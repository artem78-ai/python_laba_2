"""Тесты временного сервиса генерации комментариев."""

from pathlib import Path

import pytest

from video_comment_bot.services.generation_stub import generate_comments


async def test_generate_comments(tmp_path: Path) -> None:
    """Проверяет получение пяти тестовых комментариев."""
    video_path = tmp_path / "video.mp4"
    video_path.touch()

    comments = await generate_comments(video_path, 5)

    assert len(comments) == 5
    assert all(isinstance(comment, str) for comment in comments)


async def test_missing_video(tmp_path: Path) -> None:
    """Проверяет обработку отсутствующего видеофайла."""
    with pytest.raises(FileNotFoundError):
        await generate_comments(tmp_path / "missing.mp4", 5)
