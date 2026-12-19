"""Обработчики сообщений Telegram-бота."""

import logging
from math import ceil
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiohttp import ClientError

from video_comment_bot.analysis.gemini import GeminiVideoAnalyzer
from video_comment_bot.analysis.models import VideoAnalysis
from video_comment_bot.bot.downloads import download_video
from video_comment_bot.bot.keyboards import comments_keyboard, style_keyboard
from video_comment_bot.bot.sessions import SESSION_TIMEOUT
from video_comment_bot.bot.states import VideoStates
from video_comment_bot.bot.storage import remove_video
from video_comment_bot.config import Settings
from video_comment_bot.generation.comments import GeminiCommentGenerator
from video_comment_bot.generation.styles import CommentStyle
from video_comment_bot.pipeline import analyze_moment
from video_comment_bot.processing_log import timed_stage
from video_comment_bot.timing import (
    parse_timestamp,
    validate_timestamp,
)

logger = logging.getLogger(__name__)
router = Router()

TIMING_EXAMPLE = "Например, 83, 01:23 и 00:01:23 обозначают один и тот же момент."


@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext, bot: Bot) -> None:
    """Обрабатывает команду /start."""
    await remove_video(state)
    await state.set_state(VideoStates.waiting_for_video)

    await message.answer(
        "👋 Привет! Я предложу несколько комментариев к выбранному моменту видео.\n\n"
        f"Отправь видео или видеофайл ({video_limits(bot)}). "
        "Затем укажи время от начала ролика и выбери один из шести стилей.\n\n"
        f"⏱️ {TIMING_EXAMPLE}\n\n"
        "Для анализа я отправлю выбранный фрагмент в Google Gemini.\n"
        "Подробная инструкция — /help."
    )


@router.message(Command("help"))
async def help_handler(message: Message, bot: Bot) -> None:
    """Отправляет инструкцию по работе с ботом."""
    await message.answer(
        "ℹ️ Как получить комментарии\n\n"
        f"1. Отправь видео или видеофайл ({video_limits(bot)}).\n"
        "2. Укажи время от начала ролика в секундах, ММ:СС или ЧЧ:ММ:СС. "
        f"{TIMING_EXAMPLE}\n"
        "3. Выбери стиль. Я отправлю фрагмент в Google Gemini для анализа "
        "и пришлю варианты комментариев.\n\n"
        "Кнопки под ответом позволяют получить ещё варианты, сменить стиль, "
        "выбрать другой момент или загрузить новое видео.\n\n"
        f"После {SESSION_TIMEOUT // 60} минут бездействия я завершу сеанс "
        "и удалю свою временную копию видео. Чтобы продолжить, отправь видео заново.\n\n"
        "Чтобы завершить сеанс раньше, отправь /cancel."
    )


@router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    """Отменяет текущую операцию пользователя."""
    await remove_video(state)
    await state.set_state(VideoStates.waiting_for_video)

    await message.answer("✅ Операция отменена. Можешь отправить новое видео.")


@router.message(F.video)
@router.message(F.document.mime_type.startswith("video/"))
async def video_handler(
    message: Message,
    bot: Bot,
    state: FSMContext,
    video_directory: Path,
) -> None:
    """Скачивает видео пользователя и запрашивает тайминг."""
    video = message.video or message.document

    if video is None:
        return

    video_path = video_directory / f"{uuid4().hex}.mp4"

    await message.answer("📥 Скачиваю видео...")

    try:
        with timed_stage("Загрузка и проверка видео"):
            duration = await download_video(bot, video, video_path)
    except ValueError as error:
        await message.answer(str(error))
        return
    except RuntimeError:
        await message.answer("Не удалось проверить видео. Попробуй позже.")
        return
    except (TelegramAPIError, ClientError, OSError):
        await message.answer(
            "Не удалось скачать видео. Попробуй отправить его повторно."
        )
        return

    await remove_video(state)

    await state.update_data(
        video_path=str(video_path),
        duration=duration,
    )

    await state.set_state(VideoStates.waiting_for_timestamp)

    await message.answer(
        f"✅ Видео успешно загружено!\n"
        f"Продолжительность: {format_timestamp(ceil(duration))}\n\n"
        "⏱️ Укажи тайминг в секундах, ММ:СС или ЧЧ:ММ:СС."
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
        await message.answer("📹 Сначала отправь видео.")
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
        "🎭 Выбери стиль комментариев.", reply_markup=style_keyboard()
    )
    await state.update_data(style_message_id=prompt.message_id, result_message_id=None)
    await state.set_state(VideoStates.waiting_for_style)


@router.callback_query(F.data.in_({f"style:{style.value}" for style in CommentStyle}))
async def style_callback(callback: CallbackQuery, state: FSMContext) -> None:
    """Сохраняет выбранный стиль и запускает генерацию."""
    message = callback.message
    data = await state.get_data()

    if not data.get("video_path"):
        await callback.answer(
            "Сессия завершена. Отправь видео заново.", show_alert=True
        )
        return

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

    if not data.get("video_path"):
        await callback.answer(
            "Сессия завершена. Отправь видео заново.", show_alert=True
        )
        return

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
        await message.answer("⏱️ Укажи новый тайминг в секундах, ММ:СС или ЧЧ:ММ:СС.")

    elif callback.data == "new_video":
        await remove_video(state)
        await state.set_state(VideoStates.waiting_for_video)
        await message.answer("📹 Отправь новое видео.")


@router.message()
async def unsupported_message(message: Message, state: FSMContext, bot: Bot) -> None:
    """Подсказывает, какое сообщение ожидается на текущем этапе."""
    current_state = await state.get_state()
    if current_state == VideoStates.waiting_for_style.state:
        await message.answer("🎭 Выбери стиль комментариев с помощью кнопок.")
    elif current_state == VideoStates.waiting_for_timestamp.state:
        await message.answer("⏱️ Укажи тайминг текстом: секунды, ММ:СС или ЧЧ:ММ:СС.")
    else:
        await message.answer(f"📹 Отправь видео или видеофайл ({video_limits(bot)}).")


def video_limits(bot: Bot) -> str:
    """Описывает действующие ограничения выбранного режима Telegram Bot API."""
    return (
        "до 200 МБ, от 1 секунды до 10 минут"
        if bot.session.api.is_local
        else "до 20 МБ, без ограничения по длительности"
    )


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
    started = perf_counter()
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
            if isinstance(analysis, VideoAnalysis):
                logger.info("Использован сохранённый анализ фрагмента")
            else:
                analysis = await analyze_moment(
                    video_path, timestamp, analyzer=GeminiVideoAnalyzer(settings)
                )
                await state.update_data(analysis=analysis)

            with timed_stage("Генерация комментариев Gemini"):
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
        with timed_stage("Отправка комментариев в Telegram"):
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
        logger.info(
            "Отправлено комментариев — %d, от запроса комментариев до ответа — %.2f с",
            len(comments),
            perf_counter() - started,
        )
    finally:
        if await state.get_state() == VideoStates.processing.state:
            await state.set_state(VideoStates.waiting_for_timestamp)
