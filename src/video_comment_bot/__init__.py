"""Пакет для генерации комментариев к видео."""


def main() -> int:
    """Запустить консольный интерфейс приложения."""
    from video_comment_bot.cli import main as run_cli

    return run_cli()
