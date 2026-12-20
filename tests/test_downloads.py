"""Проверки загрузки видео без обращения к Telegram."""

from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from aiogram.types import File, Video

from video_comment_bot.bot import downloads
from video_comment_bot.metadata import VideoMetadata


def test_limits() -> None:
    """Разрешить граничные значения только в нужном режиме."""
    mb = 1024**2
    downloads.check_limits(20 * mb, 1, local=False)
    downloads.check_limits(200 * mb, 600, local=True)
    with pytest.raises(ValueError, match="20 МБ"):
        downloads.check_limits(20 * mb + 1, 10, local=False)
    with pytest.raises(ValueError, match="200 МБ"):
        downloads.check_limits(200 * mb + 1, 10, local=True)
    with pytest.raises(ValueError, match="10 минут"):
        downloads.check_limits(None, 600.1, local=True)


async def test_local_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Проверить копирование из общего тома и очистку только своей копии."""
    source = tmp_path / "telegram.mp4"
    source.write_bytes(b"video")
    destination = tmp_path / "copy.mp4"
    monkeypatch.setattr(downloads, "LOCAL_ROOT", tmp_path.resolve())
    video = Video(file_id="file", file_unique_id="uid", width=16, height=16, duration=5)
    file = File(file_id="file", file_unique_id="uid", file_path=str(source))
    async with downloads.create_bot("123456:test", local=True) as bot:
        monkeypatch.setattr(bot, "get_file", AsyncMock(return_value=file))
        monkeypatch.setattr(
            downloads, "get_video_metadata", lambda _: VideoMetadata(5.2, 16, 16)
        )
        assert await downloads.download_video(bot, video, destination) == 5.2
        assert destination.read_bytes() == source.read_bytes()
        destination.unlink()

        monkeypatch.setattr(
            downloads, "get_video_metadata", lambda _: VideoMetadata(601, 16, 16)
        )
        with pytest.raises(ValueError, match="10 минут"):
            await downloads.download_video(bot, video, destination)
        assert not destination.exists()
        assert source.read_bytes() == b"video"
