"""Тесты загрузки и проверки настроек приложения."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from video_comment_bot.config import Settings


@pytest.fixture(autouse=True)
def isolated_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Изолировать тесты от локальных настроек пользователя."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("COMMENT_COUNT", raising=False)


def test_default_settings() -> None:
    """Проверить настройки по умолчанию."""
    settings = Settings()

    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.comment_count == 3
    assert settings.gemini_api_key is None


def test_environment_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Проверить загрузку переменных окружения."""
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("COMMENT_COUNT", "5")

    settings = Settings()

    assert settings.gemini_model == "test-model"
    assert settings.comment_count == 5


def test_missing_api_key() -> None:
    """Проверить обработку отсутствующего API-ключа."""
    settings = Settings()

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        settings.require_api_key()


def test_api_key_loading(monkeypatch: pytest.MonkeyPatch) -> None:
    """Проверить получение и скрытие тестового API-ключа."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")

    settings = Settings()

    assert settings.require_api_key() == "fake-test-key"
    assert "fake-test-key" not in repr(settings)


def test_invalid_comment_count(monkeypatch: pytest.MonkeyPatch) -> None:
    """Проверить запрет нулевого количества комментариев."""
    monkeypatch.setenv("COMMENT_COUNT", "0")

    with pytest.raises(ValidationError):
        Settings()
