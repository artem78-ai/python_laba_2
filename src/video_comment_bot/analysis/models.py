"""Модели данных для хранения результатов анализа видео."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VideoAnalysis:
    """Результат анализа видеофрагмента.

    Attributes:
        visual: Описание происходящего в кадре.
        speech: Распознанная речь на языке оригинала.
        sounds: Описание музыки и окружающих звуков.
    """

    visual: str
    speech: str = ""
    sounds: str = ""
