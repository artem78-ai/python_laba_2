"""Интерфейсы взаимодействия компонентов приложения."""

from pathlib import Path
from typing import Protocol


class CommentGenerator(Protocol):
    """Интерфейс генератора комментариев к видео."""

    async def __call__(
        self,
        video_path: Path,
        timestamp: int,
    ) -> list[str]:
        """Сгенерировать комментарии к указанному моменту видео.

        Args:
            video_path: Путь к локальному видеофайлу.
            timestamp: Временная метка в секундах от начала видео.

        Returns:
            Список вариантов комментариев.

        Raises:
            FileNotFoundError: Если видеофайл не найден.
            ValueError: Если временная метка выходит за границы видео.
        """
        ...
