"""Генерация комментариев к видео с помощью Gemini API."""

import asyncio
import json
from dataclasses import asdict

from google import genai
from google.genai import errors, types
from httpx import HTTPError
from pydantic import BaseModel, ValidationError

from video_comment_bot.analysis.models import VideoAnalysis
from video_comment_bot.config import Settings
from video_comment_bot.generation.prompts import build_comment_prompt
from video_comment_bot.generation.styles import CommentStyle


class CommentsResponse(BaseModel):
    """Структура ответа Gemini со списком комментариев."""

    comments: list[str]


class GeminiCommentGenerator:
    """Генератор комментариев на основе результатов анализа видео."""

    def __init__(self, settings: Settings) -> None:
        """Инициализировать генератор с настройками приложения."""
        self.settings = settings

    async def generate(
        self,
        analysis: VideoAnalysis,
        *,
        style: CommentStyle = CommentStyle.MIXED,
    ) -> list[str]:
        """Сгенерировать комментарии к проанализированному видео.

        Args:
            analysis: Результат анализа видеофрагмента.
            style: Выбранный стиль комментариев.

        Returns:
            Список сгенерированных комментариев.

        Raises:
            ValueError: Если описание видео отсутствует.
            RuntimeError: Если генерация завершилась ошибкой.
        """
        if not analysis.visual.strip():
            raise ValueError("Описание видео не должно быть пустым.")

        api_key = self.settings.require_api_key()
        count = self.settings.comment_count

        prompt = build_comment_prompt(style, count)
        context = json.dumps(asdict(analysis), ensure_ascii=False)

        try:
            async with asyncio.timeout(60):
                async with genai.Client(api_key=api_key).aio as client:
                    response = await client.models.generate_content(
                        model=self.settings.gemini_model,
                        contents=context,
                        config=types.GenerateContentConfig(
                            system_instruction=prompt,
                            response_mime_type="application/json",
                            response_schema=CommentsResponse,
                        ),
                    )
        except errors.APIError as error:
            if error.code == 429:
                raise RuntimeError("Превышен лимит запросов Gemini.") from error

            raise RuntimeError(
                f"Ошибка генерации комментариев. Код: {error.code}."
            ) from error
        except HTTPError as error:
            raise RuntimeError("Ошибка подключения к Gemini.") from error
        except TimeoutError as error:
            raise RuntimeError("Превышено время генерации комментариев.") from error

        if not response.text:
            raise RuntimeError("Gemini вернул пустой ответ.")

        try:
            result = CommentsResponse.model_validate_json(response.text)
        except ValidationError as error:
            raise RuntimeError("Некорректный формат ответа Gemini.") from error

        comments = [comment.strip() for comment in result.comments]

        if len(comments) != count:
            raise RuntimeError("Получено неверное количество комментариев.")

        if any(not comment for comment in comments):
            raise RuntimeError("Получен пустой комментарий.")

        if len({comment.casefold() for comment in comments}) != count:
            raise RuntimeError("Получены повторяющиеся комментарии.")

        return comments
