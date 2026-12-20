"""Проверка точки входа консольного приложения."""

import sys

import pytest

from video_comment_bot import main


def test_cli_help(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Проверить успешный вывод справки консольного приложения."""
    monkeypatch.setattr(sys, "argv", ["video-comment-bot", "--help"])

    with pytest.raises(SystemExit) as result:
        main()

    assert result.value.code == 0

    output = capsys.readouterr().out

    assert "--video" in output
    assert "--time" in output
    assert "--style" in output
