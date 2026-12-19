"""Интерфейс анализатора видеофрагментов."""

from pathlib import Path
from typing import Protocol

from video_comment_bot.analysis.models import VideoAnalysis


class VideoAnalyzer(Protocol):
    """Интерфейс анализа видеофрагментов."""

    async def analyze(
        self,
        video_path: Path,
        *,
        focus_seconds: float,
    ) -> VideoAnalysis:
        """Проанализировать видеоряд, речь и окружающие звуки.

        Args:
            video_path: Путь к видеофрагменту.
            focus_seconds: Интересующий момент внутри фрагмента в секундах.

        Returns:
            Структурированный результат анализа видео.

        Raises:
            FileNotFoundError: Если видеофрагмент не найден.
            ValueError: Если видео или временная метка некорректны.
            RuntimeError: Если анализ видео завершился ошибкой.
        """
        ...
