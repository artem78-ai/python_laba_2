"""Получение метаданных видеофайлов с помощью FFprobe."""

import json
import subprocess
from dataclasses import dataclass
from math import isfinite
from pathlib import Path


@dataclass(frozen=True)
class VideoMetadata:
    """Метаданные видеофайла."""

    duration: float
    width: int
    height: int


def get_video_metadata(video_path: Path) -> VideoMetadata:
    """Получить длительность и разрешение видеофайла.

    Args:
        video_path: Путь к локальному видеофайлу.

    Returns:
        Метаданные видеофайла.

    Raises:
        FileNotFoundError: Если видеофайл не найден.
        ValueError: Если файл повреждён или не содержит видео.
        RuntimeError: Если FFprobe недоступен или превышено время ожидания.
    """
    if not video_path.is_file():
        raise FileNotFoundError(f"Видеофайл не найден: {video_path}")

    command = [
        "ffprobe",
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-select_streams",
        "V:0",
        "-show_entries",
        "stream=width,height:format=duration",
        "-of",
        "json",
        str(video_path.resolve()),
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
    except FileNotFoundError as error:
        raise RuntimeError("FFprobe не установлен.") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Превышено время анализа видео.") from error
    except subprocess.CalledProcessError as error:
        raise ValueError("Не удалось прочитать видеофайл.") from error

    try:
        data = json.loads(result.stdout)
        stream = data["streams"][0]

        duration = float(data["format"]["duration"])
        width = int(stream["width"])
        height = int(stream["height"])
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ValueError("Некорректные метаданные видеофайла.") from error

    if not isfinite(duration) or duration <= 0:
        raise ValueError("Некорректная длительность видео.")

    if width <= 0 or height <= 0:
        raise ValueError("Некорректное разрешение видео.")

    return VideoMetadata(
        duration=duration,
        width=width,
        height=height,
    )
