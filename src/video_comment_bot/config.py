"""Загрузка и проверка настроек приложения."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения и модели Gemini."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    gemini_api_key: SecretStr | None = Field(default=None, repr=False)
    gemini_model: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    comment_count: int = Field(default=3, ge=1)

    def require_api_key(self) -> str:
        """Получить API-ключ для обращения к Gemini.

        Returns:
            API-ключ Gemini.

        Raises:
            ValueError: Если API-ключ отсутствует или пуст.
        """
        if self.gemini_api_key is None:
            raise ValueError("Не задана переменная GEMINI_API_KEY.")

        key = self.gemini_api_key.get_secret_value().strip()

        if not key:
            raise ValueError("Не задана переменная GEMINI_API_KEY.")

        return key
