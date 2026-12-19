"""Обработчики сообщений Telegram-бота."""

from pathlib import Path
from uuid import uuid4

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from video_comment_bot.bot.keyboards import comments_keyboard, style_keyboard
from video_comment_bot.bot.states import VideoStates
from video_comment_bot.bot.storage import remove_video
from video_comment_bot.generation.styles import CommentStyle
from video_comment_bot.pipeline import generate_comments
from video_comment_bot.utils.timestamp import (
    parse_timestamp,
    validate_timestamp,
)

router = Router()


@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext) -> None:
    """Обрабатывает команду /start."""
    await remove_video(state)
    await state.set_state(VideoStates.waiting_for_video)

    await message.answer(
        "Привет! Я бот для генерации комментариев к видео.\n\n"
        "Для начала отправь мне видео."
    )


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    """Отправляет инструкцию по работе с ботом."""
    await message.answer(
        "Как пользоваться ботом:\n\n"
        "1. Отправь видео.\n"
        "2. Укажи тайминг в формате ММ:СС.\n"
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

    video_path = video_directory / f"{uuid4().hex}.mp4"

    await message.answer("Скачиваю видео...")

    try:
        await bot.download(video, destination=video_path)
    except (TelegramAPIError, OSError):
        video_path.unlink(missing_ok=True)
        await message.answer(
            "Не удалось скачать видео. Попробуй отправить его повторно."
        )
        return

    await remove_video(state)

    await state.update_data(
        video_path=str(video_path),
        duration=video.duration,
    )

    await state.set_state(VideoStates.waiting_for_timestamp)

    minutes, seconds = divmod(int(video.duration), 60)

    await message.answer(
        f"Видео успешно загружено!\n"
        f"Продолжительность: {minutes:02d}:{seconds:02d}\n\n"
        "Укажи тайминг в формате ММ:СС."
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

    await state.update_data(timestamp=timestamp, style=None, result_message_id=None)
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
            style_message_id=None,
            result_message_id=None,
        )
        await state.set_state(VideoStates.waiting_for_timestamp)
        await message.answer("Укажи новый тайминг.")

    elif callback.data == "new_video":
        await remove_video(state)
        await state.set_state(VideoStates.waiting_for_video)
        await message.answer("Отправь новое видео.")


async def send_comments(
    message: Message,
    state: FSMContext,
    video_path: Path,
    timestamp: int,
    style: CommentStyle,
) -> None:
    """Генерирует и отправляет комментарии с клавиатурой."""
    await message.answer("Генерирую комментарии...")

    try:
        comments = await generate_comments(video_path, timestamp, style=style)
    except (OSError, ValueError, RuntimeError):
        await message.answer("Не удалось сгенерировать комментарии.")
        return

    formatted_comments = "\n".join(
        f"{index}. {comment}" for index, comment in enumerate(comments, start=1)
    )

    hours, remainder = divmod(timestamp, 3600)
    minutes, seconds = divmod(remainder, 60)

    timing = (
        f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        if hours
        else f"{minutes:02d}:{seconds:02d}"
    )

    result_message = await message.answer(
        f"Комментарии к моменту {timing}:\n\n{formatted_comments}",
        reply_markup=comments_keyboard(),
    )

    await state.update_data(
        timestamp=timestamp,
        style=style.value,
        style_message_id=None,
        result_message_id=result_message.message_id,
    )
    await state.set_state(VideoStates.waiting_for_timestamp)
