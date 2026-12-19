"""Обработчики сообщений Telegram-бота."""

import asyncio
from math import ceil
from pathlib import Path
from uuid import uuid4

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from video_comment_bot.analysis.gemini import GeminiVideoAnalyzer
from video_comment_bot.analysis.models import VideoAnalysis
from video_comment_bot.bot.keyboards import comments_keyboard, style_keyboard
from video_comment_bot.bot.states import VideoStates
from video_comment_bot.bot.storage import remove_video
from video_comment_bot.config import Settings
from video_comment_bot.generation.comments import GeminiCommentGenerator
from video_comment_bot.generation.styles import CommentStyle
from video_comment_bot.metadata import get_video_metadata
from video_comment_bot.pipeline import analyze_moment
from video_comment_bot.utils.timestamp import (
    parse_timestamp,
    validate_timestamp,
)

router = Router()
MAX_VIDEO_SIZE = 20 * 1024 * 1024


@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext) -> None:
    """Обрабатывает команду /start."""
    await remove_video(state)
    await state.set_state(VideoStates.waiting_for_video)

    await message.answer(
        "👋 Привет! Я помогу придумать комментарии к выбранному моменту видео.\n\n"
        "Отправь видео, укажи тайминг и выбери стиль комментариев.\n\n"
        "Для анализа выбранный фрагмент будет передан в Google Gemini."
    )


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    """Отправляет инструкцию по работе с ботом."""
    await message.answer(
        "Как пользоваться ботом:\n\n"
        "1. Отправь видео.\n"
        "2. Укажи тайминг в формате ММ:СС или ЧЧ:ММ:СС.\n"
        "3. Выбери стиль комментариев.\n"
        "4. Получи сгенерированные комментарии.\n\n"
        "Для отмены операции используй /cancel."
    )


@router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    """Отменяет текущую операцию пользователя."""
    await remove_video(state)
    await state.set_state(VideoStates.waiting_for_video)

    await message.answer("Операция отменена. Можешь отправить новое видео.")


@router.message(F.video)
async def video_handler(
    message: Message,
    bot: Bot,
    state: FSMContext,
    video_directory: Path,
) -> None:
    """Скачивает видео пользователя и запрашивает тайминг."""
    video = message.video

    if video is None:
        return

    if video.file_size is not None and video.file_size > MAX_VIDEO_SIZE:
        await message.answer("Видео слишком большое. Максимальный размер — 20 МБ.")
        return

    video_path = video_directory / f"{uuid4().hex}.mp4"

    await message.answer("📥 Скачиваю видео...")

    try:
        await bot.download(video, destination=video_path)
    except (TelegramAPIError, OSError):
        video_path.unlink(missing_ok=True)
        await message.answer(
            "Не удалось скачать видео. Попробуй отправить его повторно."
        )
        return

    try:
        if video_path.stat().st_size > MAX_VIDEO_SIZE:
            video_path.unlink(missing_ok=True)
            await message.answer("Видео слишком большое. Максимальный размер — 20 МБ.")
            return
        metadata = await asyncio.to_thread(get_video_metadata, video_path)
    except (OSError, ValueError, RuntimeError) as error:
        video_path.unlink(missing_ok=True)
        await message.answer(f"Не удалось обработать видео. {error}")
        return

    await remove_video(state)

    await state.update_data(
        video_path=str(video_path),
        duration=metadata.duration,
    )

    await state.set_state(VideoStates.waiting_for_timestamp)

    await message.answer(
        f"✅ Видео успешно загружено!\n"
        f"Продолжительность: {format_timestamp(ceil(metadata.duration))}\n\n"
        "Укажи тайминг в формате ММ:СС или ЧЧ:ММ:СС."
    )


@router.message(VideoStates.waiting_for_timestamp, F.text)
async def timestamp_handler(
    message: Message,
    state: FSMContext,
) -> None:
    """Обрабатывает введённый пользователем тайминг."""
    text = message.text

    if text is None:
        return

    data = await state.get_data()
    duration = data.get("duration")
    video_path = data.get("video_path")

    if not isinstance(duration, (int, float)) or not isinstance(video_path, str):
        await message.answer("Сначала отправь видео.")
        await state.set_state(VideoStates.waiting_for_video)
        return

    try:
        timestamp = parse_timestamp(text)
        validate_timestamp(timestamp, duration)
    except ValueError as error:
        await message.answer(f"{error}\nПопробуй указать тайминг повторно.")
        return

    await state.update_data(
        timestamp=timestamp, style=None, analysis=None, result_message_id=None
    )
    await ask_style(message, state)


async def ask_style(message: Message, state: FSMContext) -> None:
    """Запрашивает стиль комментариев для выбранного тайминга."""
    prompt = await message.answer(
        "Выбери стиль комментариев.", reply_markup=style_keyboard()
    )
    await state.update_data(style_message_id=prompt.message_id, result_message_id=None)
    await state.set_state(VideoStates.waiting_for_style)


@router.callback_query(F.data.in_({f"style:{style.value}" for style in CommentStyle}))
async def style_callback(callback: CallbackQuery, state: FSMContext) -> None:
    """Сохраняет выбранный стиль и запускает генерацию."""
    message = callback.message
    data = await state.get_data()

    if (
        not isinstance(message, Message)
        or message.message_id != data.get("style_message_id")
        or await state.get_state() != VideoStates.waiting_for_style.state
    ):
        await callback.answer("Эти кнопки больше неактуальны.")
        return

    video_path = data.get("video_path")
    timestamp = data.get("timestamp")
    if not isinstance(video_path, str) or not isinstance(timestamp, int):
        await callback.answer("Сначала отправь видео и укажи тайминг.")
        return

    if callback.data is None:
        await callback.answer("Не удалось определить стиль.")
        return

    style = CommentStyle(callback.data.removeprefix("style:"))
    await callback.answer()
    await state.update_data(style=style.value)
    await send_comments(message, state, Path(video_path), timestamp, style)


@router.callback_query(
    F.data.in_({"regenerate", "change_style", "new_timestamp", "new_video"})
)
async def comments_callback(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Обрабатывает кнопки под сгенерированными комментариями."""
    message = callback.message

    if not isinstance(message, Message):
        await callback.answer("Сообщение недоступно.")
        return

    data = await state.get_data()

    if message.message_id != data.get("result_message_id"):
        await callback.answer("Эти кнопки больше неактуальны.")
        return

    await callback.answer()

    if callback.data == "regenerate":
        video_path = data.get("video_path")
        timestamp = data.get("timestamp")
        style = data.get("style")

        if (
            isinstance(video_path, str)
            and isinstance(timestamp, int)
            and isinstance(style, str)
        ):
            await send_comments(
                message,
                state,
                Path(video_path),
                timestamp,
                CommentStyle(style),
            )

    elif callback.data == "change_style":
        await ask_style(message, state)

    elif callback.data == "new_timestamp":
        await state.update_data(
            timestamp=None,
            style=None,
            analysis=None,
            style_message_id=None,
            result_message_id=None,
        )
        await state.set_state(VideoStates.waiting_for_timestamp)
        await message.answer("Укажи новый тайминг.")

    elif callback.data == "new_video":
        await remove_video(state)
        await state.set_state(VideoStates.waiting_for_video)
        await message.answer("Отправь новое видео.")


@router.message()
async def unsupported_message(message: Message, state: FSMContext) -> None:
    """Подсказывает, какое сообщение ожидается на текущем этапе."""
    current_state = await state.get_state()
    if current_state == VideoStates.waiting_for_style.state:
        await message.answer("Выбери стиль комментариев с помощью кнопок.")
    elif current_state == VideoStates.waiting_for_timestamp.state:
        await message.answer("Укажи тайминг текстом в формате ММ:СС или ЧЧ:ММ:СС.")
    else:
        await message.answer("Отправь видео обычным видеосообщением, до 20 МБ.")


def format_timestamp(timestamp: int) -> str:
    """Форматирует количество секунд в тайминг."""
    hours, remainder = divmod(timestamp, 3600)
    minutes, seconds = divmod(remainder, 60)
    return (
        f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        if hours
        else f"{minutes:02d}:{seconds:02d}"
    )


async def send_comments(
    message: Message,
    state: FSMContext,
    video_path: Path,
    timestamp: int,
    style: CommentStyle,
) -> None:
    """Генерирует и отправляет комментарии с клавиатурой."""
    data = await state.get_data()
    analysis = data.get("analysis")
    await state.update_data(style_message_id=None, result_message_id=None)
    await state.set_state(VideoStates.processing)
    try:
        await message.answer(
            "⏳ Генерирую новые комментарии..."
            if isinstance(analysis, VideoAnalysis)
            else "⏳ Анализирую видео и генерирую комментарии..."
        )
        try:
            settings = Settings()
            settings.require_api_key()
            if not isinstance(analysis, VideoAnalysis):
                analysis = await analyze_moment(
                    video_path, timestamp, analyzer=GeminiVideoAnalyzer(settings)
                )
                await state.update_data(analysis=analysis)

            comments = await GeminiCommentGenerator(settings).generate(
                analysis, style=style
            )
        except FileNotFoundError:
            await remove_video(state)
            await state.set_state(VideoStates.waiting_for_video)
            await message.answer("Видеофайл не найден. Отправь видео повторно.")
            return
        except (OSError, ValueError):
            await message.answer("Не удалось обработать видео. Проверь файл и тайминг.")
            await state.set_state(VideoStates.waiting_for_timestamp)
            return
        except RuntimeError:
            await message.answer(
                "Не удалось выполнить анализ или генерацию комментариев. "
                "Попробуй ещё раз немного позже."
            )
            await ask_style(message, state)
            return

        formatted_comments = "\n".join(
            f"{index}. {comment}" for index, comment in enumerate(comments, start=1)
        )
        result_message = await message.answer(
            f"🎬 Комментарии к моменту {format_timestamp(timestamp)}:\n\n"
            f"{formatted_comments}",
            reply_markup=comments_keyboard(),
        )
        await state.update_data(
            timestamp=timestamp,
            style=style.value,
            result_message_id=result_message.message_id,
        )
    finally:
        if await state.get_state() == VideoStates.processing.state:
            await state.set_state(VideoStates.waiting_for_timestamp)
