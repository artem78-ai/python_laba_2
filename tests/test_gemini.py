"""Тесты интеграции с Gemini API без сетевых запросов."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.genai import errors, types
from httpx import HTTPError

from video_comment_bot.analysis import gemini
from video_comment_bot.analysis.gemini import GeminiVideoAnalyzer
from video_comment_bot.analysis.models import VideoAnalysis
from video_comment_bot.config import Settings
from video_comment_bot.metadata import VideoMetadata

VIDEO_PATH = Path("test_video.mp4")
FILE_NAME = "files/test-video"

VALID_RESPONSE = """
{
    "visual": "Кот прыгает на диван",
    "speech": "Смотри на кота",
    "sounds": "Звук прыжка"
}
"""


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> MagicMock:
    """Создать имитацию клиента Gemini и метаданных видео."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("COMMENT_COUNT", "3")

    metadata = VideoMetadata(
        duration=10.0,
        width=640,
        height=360,
    )

    monkeypatch.setattr(
        gemini,
        "get_video_metadata",
        MagicMock(return_value=metadata),
    )

    mock_client = MagicMock()

    video = types.File(
        name=FILE_NAME,
        state=types.FileState.ACTIVE,
    )

    mock_client.files.upload = AsyncMock(return_value=video)
    mock_client.files.get = AsyncMock(return_value=video)
    mock_client.files.delete = AsyncMock()

    mock_client.models.generate_content = AsyncMock(
        return_value=SimpleNamespace(text=VALID_RESPONSE),
    )

    client_factory = MagicMock()
    client_factory.return_value.aio.__aenter__.return_value = mock_client

    monkeypatch.setattr(
        "video_comment_bot.analysis.gemini.genai.Client", client_factory
    )

    return mock_client


def run_analysis(focus_seconds: float = 5.0) -> VideoAnalysis:
    """Запустить анализ тестового видеофрагмента."""
    analyzer = GeminiVideoAnalyzer(Settings())

    return asyncio.run(
        analyzer.analyze(
            VIDEO_PATH,
            focus_seconds=focus_seconds,
        )
    )


def test_successful_analysis(client: MagicMock) -> None:
    """Проверить успешный анализ видеофрагмента."""
    result = run_analysis(2.5)

    assert result.visual == "Кот прыгает на диван"
    assert result.speech == "Смотри на кота"
    assert result.sounds == "Звук прыжка"

    client.files.upload.assert_awaited_once_with(file=VIDEO_PATH)
    client.models.generate_content.assert_awaited_once()
    client.files.delete.assert_awaited_once_with(name=FILE_NAME)

    request = client.models.generate_content.await_args.kwargs

    assert request["model"] == "test-model"
    assert "2.50" in request["contents"][1]


def test_video_processing(client: MagicMock) -> None:
    """Проверить ожидание завершения обработки видео."""
    client.files.upload.return_value = types.File(
        name=FILE_NAME,
        state=types.FileState.PROCESSING,
    )

    with patch.object(asyncio, "sleep", new_callable=AsyncMock) as sleep:
        result = run_analysis()

    assert result.visual == "Кот прыгает на диван"

    sleep.assert_awaited_once()
    client.files.get.assert_awaited_once_with(name=FILE_NAME)
    client.files.delete.assert_awaited_once_with(name=FILE_NAME)


def test_failed_processing(client: MagicMock) -> None:
    """Проверить ошибку обработки видео на сервере Gemini."""
    client.files.upload.return_value = types.File(
        name=FILE_NAME,
        state=types.FileState.FAILED,
    )

    with pytest.raises(RuntimeError, match="не смог обработать"):
        run_analysis()

    client.models.generate_content.assert_not_awaited()
    client.files.delete.assert_awaited_once_with(name=FILE_NAME)


@pytest.mark.parametrize(
    ("response_text", "error_message"),
    [
        ("", "пустой ответ"),
        ("incorrect json", "Некорректный формат"),
        ('{"visual": "Кот"}', "Некорректный формат"),
        (
            '{"visual": "  ", "speech": "", "sounds": ""}',
            "не вернул описание",
        ),
    ],
)
def test_invalid_response(
    client: MagicMock,
    response_text: str,
    error_message: str,
) -> None:
    """Проверить обработку некорректных ответов модели."""
    client.models.generate_content.return_value = SimpleNamespace(
        text=response_text,
    )

    with pytest.raises(RuntimeError, match=error_message):
        run_analysis()

    client.files.delete.assert_awaited_once_with(name=FILE_NAME)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (errors.APIError(429, {}), "Превышен лимит"),
        (errors.APIError(400, {}), "Код: 400"),
        (HTTPError("Connection failed"), "Ошибка подключения"),
        (TimeoutError(), "Превышено время ожидания"),
    ],
)
def test_api_errors(
    client: MagicMock,
    error: Exception,
    message: str,
) -> None:
    """Проверить обработку ошибок API и сети."""
    client.models.generate_content.side_effect = error

    with pytest.raises(RuntimeError, match=message):
        run_analysis()

    client.files.delete.assert_awaited_once_with(name=FILE_NAME)


@pytest.mark.parametrize(
    "focus_seconds",
    [-1.0, 10.0, float("inf"), float("nan")],
)
def test_invalid_focus(
    client: MagicMock,
    focus_seconds: float,
) -> None:
    """Проверить отклонение некорректного тайминга."""
    with pytest.raises(ValueError, match="Временная метка"):
        run_analysis(focus_seconds)

    client.files.upload.assert_not_awaited()
    client.models.generate_content.assert_not_awaited()


def test_missing_file_name(client: MagicMock) -> None:
    """Проверить отсутствие идентификатора загруженного файла."""
    client.files.upload.return_value = types.File(
        state=types.FileState.ACTIVE,
    )

    with pytest.raises(RuntimeError, match="идентификатор файла"):
        run_analysis()

    client.models.generate_content.assert_not_awaited()
    client.files.delete.assert_not_awaited()


def test_file_deletion_error(client: MagicMock) -> None:
    """Проверить сохранение результата при ошибке удаления файла."""
    client.files.delete.side_effect = HTTPError("Connection failed")

    result = run_analysis()

    assert result.visual == "Кот прыгает на диван"
    client.files.delete.assert_awaited_once_with(name=FILE_NAME)
