"""Замеры этапов обработки без записи содержимого запросов и ответов."""

import asyncio
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter

logger = logging.getLogger(__name__)
logger.addHandler(logging.NullHandler())  # CLI сам выводит ошибки пользователю.


def configure_logging() -> None:
    """Включить подробные логи приложения и различать параллельные задачи."""
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s [%(taskName)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("video_comment_bot").setLevel(logging.INFO)


@contextmanager
def timed_stage(name: str) -> Iterator[None]:
    """Измерить этап и передать исключение вызывающему коду без изменений."""
    start = perf_counter()
    logger.info("%s — начало", name)
    try:
        yield
    except asyncio.CancelledError:
        logger.info("%s — отмена через %.2f с", name, perf_counter() - start)
        raise
    except Exception as error:
        # Текст исключения может содержать URL с токеном или путь к файлу.
        logger.warning(
            "%s — ошибка %s через %.2f с",
            name,
            type(error).__name__,
            perf_counter() - start,
        )
        raise
    else:
        logger.info("%s — готово за %.2f с", name, perf_counter() - start)
