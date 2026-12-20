"""Загрузка видео из облачного или локального Telegram Bot API."""

import asyncio
from pathlib import Path

from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.types import Document, Video

from video_comment_bot.metadata import get_video_metadata

LOCAL_API = TelegramAPIServer.from_base("http://telegram-api:8081", is_local=True)
LOCAL_ROOT = Path("/var/lib/telegram-bot-api")
DOWNLOAD_TIMEOUT = 300


def create_bot(token: str, *, local: bool) -> Bot:
    """Выбрать сервер Telegram при запуске бота."""
    if local:
        return Bot(token=token, session=AiohttpSession(api=LOCAL_API))
    return Bot(token=token)


def check_limits(size: int | None, duration: float | None, *, local: bool) -> None:
    """Проверить известные параметры до загрузки и фактические после неё."""
    limit_mb = 200 if local else 20
    if size is not None and size > limit_mb * 1024**2:
        raise ValueError(f"Видео слишком большое. Максимальный размер — {limit_mb} МБ.")
    if local and duration is not None and not 1 <= duration <= 600:
        raise ValueError("Отправь видео длительностью от 1 секунды до 10 минут.")


async def download_video(bot: Bot, video: Video | Document, destination: Path) -> float:
    """Сохранить отдельную копию для диалога и вернуть длительность по FFprobe."""
    local = bot.session.api.is_local
    duration = video.duration if isinstance(video, Video) else None
    check_limits(video.file_size, duration or None, local=local)
    file = await bot.get_file(video.file_id, request_timeout=DOWNLOAD_TIMEOUT)
    if not file.file_path:
        raise ValueError("Telegram не вернул путь к видео. Отправь файл повторно.")
    check_limits(file.file_size, None, local=local)
    if local:
        source = Path(file.file_path).resolve()
        if not source.is_relative_to(LOCAL_ROOT) or not source.is_file():
            raise ValueError("Файл недоступен на сервере Telegram. Попробуй ещё раз.")
        check_limits(source.stat().st_size, None, local=True)

    try:
        await bot.download_file(
            file.file_path, destination=destination, timeout=DOWNLOAD_TIMEOUT
        )
        size = destination.stat().st_size
        check_limits(size, None, local=local)
        metadata = await asyncio.to_thread(get_video_metadata, destination)
        check_limits(size, metadata.duration, local=local)
        return metadata.duration
    except (Exception, asyncio.CancelledError):
        destination.unlink(missing_ok=True)
        raise
