"""Нарезка видеофрагментов с помощью FFmpeg."""

import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

from video_comment_bot.metadata import get_video_metadata
from video_comment_bot.timing import calculate_fragment_bounds

MAX_FRAGMENT_SIDE = 960
MAX_FRAGMENT_FPS = 15

# Сначала отбрасываем лишние кадры, чтобы не масштабировать их.
# У некоторых файлов FFmpeg не определяет исходную частоту кадров.
VIDEO_FILTER = (
    f"fps='if(gt(source_fps,0),min(source_fps,{MAX_FRAGMENT_FPS}),{MAX_FRAGMENT_FPS})'"
    ":eof_action=pass,"
    f"scale=w='min(iw,{MAX_FRAGMENT_SIDE})':h='min(ih,{MAX_FRAGMENT_SIDE})'"
    ":force_original_aspect_ratio=decrease:force_divisible_by=2"
)


def extract_video_fragment(
    video_path: Path,
    timestamp: int,
    output_dir: Path,
    *,
    context_seconds: float = 5.0,
) -> Path:
    """Извлечь видеофрагмент вокруг указанной временной метки.

    Args:
        video_path: Путь к исходному видеофайлу.
        timestamp: Временная метка в секундах.
        output_dir: Директория для сохранения фрагмента.
        context_seconds: Размер контекста с каждой стороны метки.

    Returns:
        Путь к созданному видеофрагменту.

    Raises:
        FileNotFoundError: Если исходное видео не найдено.
        ValueError: Если видео или временная метка некорректны.
        RuntimeError: Если обработка видео завершилась ошибкой.
    """
    metadata = get_video_metadata(video_path)

    start, end = calculate_fragment_bounds(
        timestamp=timestamp,
        duration=metadata.duration,
        context_seconds=context_seconds,
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    with NamedTemporaryFile(
        prefix="fragment_",
        suffix=".mp4",
        dir=output_dir,
        delete=False,
    ) as output_file:
        output_path = Path(output_file.name)

    command = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-ss",
        str(start),
        "-i",
        str(video_path.resolve()),
        "-t",
        str(end - start),
        "-map",
        "0:V:0",
        "-map",
        "0:a:0?",
        "-vf",
        VIDEO_FILTER,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(output_path),
    ]

    try:
        subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
        get_video_metadata(output_path)
    except FileNotFoundError as error:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("FFmpeg не установлен.") from error
    except subprocess.TimeoutExpired as error:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("Превышено время обработки видео.") from error
    except (subprocess.CalledProcessError, ValueError, RuntimeError) as error:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("Не удалось создать видеофрагмент.") from error

    return output_path
