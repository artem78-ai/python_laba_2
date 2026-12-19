"""Консольный интерфейс генератора комментариев к видео."""

import argparse
import asyncio
import sys
import time
from math import isfinite
from pathlib import Path

from pydantic import ValidationError

from video_comment_bot.generation.styles import CommentStyle
from video_comment_bot.pipeline import DEFAULT_CONTEXT_SECONDS, generate_comments
from video_comment_bot.timing import parse_timestamp


def create_parser() -> argparse.ArgumentParser:
    """Создать парсер аргументов командной строки."""
    parser = argparse.ArgumentParser(
        prog="video-comment-bot",
        description="Генерация комментариев к выбранному моменту видео.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры использования:

  uv run video-comment-bot --video video.mp4 --time 83

  uv run video-comment-bot --video video.mp4 --time 01:23 --style funny

  uv run video-comment-bot --video video.mp4 --time 00:15 --context 10
""",
    )

    parser.add_argument(
        "-v",
        "--video",
        type=Path,
        required=True,
        help="Путь к видеофайлу.",
    )

    parser.add_argument(
        "-t",
        "--time",
        required=True,
        help="Тайминг в формате СС, ММ:СС или ЧЧ:ММ:СС.",
    )

    parser.add_argument(
        "-s",
        "--style",
        choices=[style.value for style in CommentStyle],
        default=CommentStyle.MIXED.value,
        help="Стиль комментариев. По умолчанию mixed.",
    )

    parser.add_argument(
        "-c",
        "--context",
        type=float,
        default=DEFAULT_CONTEXT_SECONDS,
        help="Размер контекста с каждой стороны тайминга в секундах.",
    )

    return parser


def print_comments(comments: list[str], elapsed: float) -> None:
    """Вывести сгенерированные комментарии и время обработки."""
    print()
    print("СГЕНЕРИРОВАННЫЕ КОММЕНТАРИИ")
    print("-" * 50)

    for number, comment in enumerate(comments, start=1):
        print(f"{number}. {comment}")

    print("-" * 50)
    print(f"Время обработки: {elapsed:.2f} сек.")


def main() -> int:
    """Запустить консольное приложение."""
    parser = create_parser()
    args = parser.parse_args()

    try:
        video_path: Path = args.video.expanduser()
        timestamp = parse_timestamp(args.time)
        style = CommentStyle(args.style)
        context_seconds: float = args.context

        if not video_path.is_file():
            raise FileNotFoundError(f"Видеофайл не найден: {video_path}")

        if not isfinite(context_seconds) or context_seconds <= 0:
            raise ValueError("Размер контекста должен быть положительным.")

        print("VIDEO COMMENT BOT")
        print("-" * 50)
        print(f"Видео: {video_path.name}")
        print(f"Тайминг: {timestamp} сек.")
        print(f"Стиль: {style.value}")
        print(f"Контекст: {context_seconds:g} сек. с каждой стороны")
        print("-" * 50)
        print("Обрабатываем видео и генерируем комментарии...")

        start_time = time.perf_counter()

        comments = asyncio.run(
            generate_comments(
                video_path=video_path,
                timestamp=timestamp,
                style=style,
                context_seconds=context_seconds,
            )
        )

        elapsed = time.perf_counter() - start_time

        print_comments(comments, elapsed)

    except ValidationError:
        print("Ошибка: проверьте настройки приложения в .env.", file=sys.stderr)
        return 1
    except (ValueError, RuntimeError, OSError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nОбработка отменена пользователем.", file=sys.stderr)
        return 130

    return 0
