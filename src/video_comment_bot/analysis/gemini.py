"""Анализ видеофрагментов с помощью Gemini API."""

import asyncio
import logging
from math import isfinite
from pathlib import Path

from google import genai
from google.genai import errors, types
from google.genai.client import AsyncClient
from httpx import HTTPError
from pydantic import BaseModel, ValidationError

from video_comment_bot.analysis.models import VideoAnalysis
from video_comment_bot.analysis.prompts import build_analysis_prompt
from video_comment_bot.config import Settings
from video_comment_bot.metadata import get_video_metadata

logger = logging.getLogger(__name__)


class AnalysisResponse(BaseModel):
    """Структура ответа модели Gemini."""

    visual: str
    speech: str
    sounds: str


class GeminiVideoAnalyzer:
    """Анализатор видеофрагментов на основе Gemini API."""

    def __init__(self, settings: Settings) -> None:
        """Инициализировать анализатор с настройками приложения."""
        self.settings = settings

    async def analyze(
        self,
        video_path: Path,
        *,
        focus_seconds: float,
    ) -> VideoAnalysis:
        """Проанализировать видеофрагмент вокруг выбранного момента.

        Args:
            video_path: Путь к видеофрагменту.
            focus_seconds: Временная метка внутри фрагмента.

        Returns:
            Результат анализа видеоряда, речи и звуков.

        Raises:
            FileNotFoundError: Если видеофайл не найден.
            ValueError: Если параметры анализа некорректны.
            RuntimeError: Если Gemini не смог обработать видео.
        """
        metadata = await asyncio.to_thread(get_video_metadata, video_path)

        if not isfinite(focus_seconds) or not 0 <= focus_seconds < metadata.duration:
            raise ValueError("Временная метка выходит за границы фрагмента.")

        api_key = self.settings.require_api_key()

        try:
            async with genai.Client(api_key=api_key).aio as client:
                return await self._process_video(
                    client,
                    video_path,
                    focus_seconds,
                )
        except errors.APIError as error:
            if error.code == 429:
                raise RuntimeError("Превышен лимит запросов Gemini.") from error

            raise RuntimeError(f"Ошибка Gemini API. Код: {error.code}.") from error
        except HTTPError as error:
            raise RuntimeError("Ошибка подключения к Gemini.") from error
        except TimeoutError as error:
            raise RuntimeError("Превышено время ожидания Gemini.") from error

    async def _process_video(
        self,
        client: AsyncClient,
        video_path: Path,
        focus_seconds: float,
    ) -> VideoAnalysis:
        """Загрузить видео, получить результат и удалить файл."""
        async with asyncio.timeout(120):
            video = await client.files.upload(file=video_path)

        file_name = video.name

        if not file_name:
            raise RuntimeError("Gemini не вернул идентификатор файла.")

        try:
            async with asyncio.timeout(120):
                while video.state == types.FileState.PROCESSING:
                    await asyncio.sleep(2)
                    video = await client.files.get(name=file_name)

                if video.state != types.FileState.ACTIVE:
                    raise RuntimeError("Gemini не смог обработать видеофайл.")

                return await self._request_analysis(
                    client,
                    video,
                    focus_seconds,
                )
        finally:
            try:
                async with asyncio.timeout(15):
                    await client.files.delete(name=file_name)
            except (errors.APIError, HTTPError, TimeoutError):
                logger.warning("Не удалось удалить файл с сервера Gemini.")

    async def _request_analysis(
        self,
        client: AsyncClient,
        video: types.File,
        focus_seconds: float,
    ) -> VideoAnalysis:
        """Отправить запрос к модели и проверить полученный ответ."""
        prompt = build_analysis_prompt(focus_seconds)

        response = await client.models.generate_content(
            model=self.settings.gemini_model,
            contents=[video, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=AnalysisResponse,
            ),
        )

        if not response.text:
            raise RuntimeError("Gemini вернул пустой ответ.")

        try:
            result = AnalysisResponse.model_validate_json(response.text)
        except ValidationError as error:
            raise RuntimeError("Некорректный формат ответа Gemini.") from error

        if not result.visual.strip():
            raise RuntimeError("Gemini не вернул описание видеоряда.")

        return VideoAnalysis(
            visual=result.visual.strip(),
            speech=result.speech.strip(),
            sounds=result.sounds.strip(),
        )
