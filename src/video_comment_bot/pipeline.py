"""Объединение обработки видео, анализа и генерации комментариев."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from video_comment_bot.analysis.contracts import VideoAnalyzer
from video_comment_bot.analysis.gemini import GeminiVideoAnalyzer
from video_comment_bot.analysis.models import VideoAnalysis
from video_comment_bot.config import Settings
from video_comment_bot.generation.comments import GeminiCommentGenerator
from video_comment_bot.generation.styles import CommentStyle
from video_comment_bot.processing_log import timed_stage
from video_comment_bot.trimming import extract_video_fragment

DEFAULT_CONTEXT_SECONDS = 5.0


async def analyze_moment(
    video_path: Path,
    timestamp: int,
    *,
    analyzer: VideoAnalyzer,
    context_seconds: float = DEFAULT_CONTEXT_SECONDS,
) -> VideoAnalysis:
    """Извлечь и проанализировать выбранный момент видео.

    Args:
        video_path: Путь к исходному видеофайлу.
        timestamp: Временная метка в секундах.
        analyzer: Анализатор видеофрагментов.
        context_seconds: Размер контекста с каждой стороны метки.

    Returns:
        Результат анализа видеофрагмента.

    Raises:
        FileNotFoundError: Если видеофайл не найден.
        ValueError: Если параметры обработки некорректны.
        RuntimeError: Если обработка или анализ завершились ошибкой.
    """
    with TemporaryDirectory(prefix="video_comment_") as folder:
        with timed_stage("Нарезка видео FFmpeg"):
            fragment = await asyncio.to_thread(
                extract_video_fragment,
                video_path=video_path,
                timestamp=timestamp,
                output_dir=Path(folder),
                context_seconds=context_seconds,
            )

        focus_seconds = min(float(timestamp), context_seconds)

        with timed_stage("Анализ фрагмента Gemini"):
            return await analyzer.analyze(
                fragment,
                focus_seconds=focus_seconds,
            )


async def generate_comments(
    video_path: Path,
    timestamp: int,
    *,
    style: CommentStyle = CommentStyle.MIXED,
    context_seconds: float = DEFAULT_CONTEXT_SECONDS,
) -> list[str]:
    """Сгенерировать комментарии к выбранному моменту видео.

    Args:
        video_path: Путь к исходному видеофайлу.
        timestamp: Временная метка в секундах.
        style: Стиль генерируемых комментариев.
        context_seconds: Размер контекста с каждой стороны метки.

    Returns:
        Список готовых комментариев.

    Raises:
        FileNotFoundError: Если видеофайл не найден.
        ValueError: Если параметры или настройки некорректны.
        RuntimeError: Если обработка видео завершилась ошибкой.
    """
    settings = Settings()
    settings.require_api_key()

    analyzer = GeminiVideoAnalyzer(settings)
    generator = GeminiCommentGenerator(settings)

    analysis = await analyze_moment(
        video_path=video_path,
        timestamp=timestamp,
        analyzer=analyzer,
        context_seconds=context_seconds,
    )

    return await generator.generate(
        analysis,
        style=style,
    )
