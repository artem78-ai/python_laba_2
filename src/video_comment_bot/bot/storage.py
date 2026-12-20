"""Управление временными видеофайлами."""

from pathlib import Path

from aiogram.fsm.context import FSMContext


async def remove_video(state: FSMContext) -> None:
    """Удаляет ранее загруженное пользователем видео."""
    data = await state.get_data()
    video_path = data.get("video_path")

    if isinstance(video_path, str):
        Path(video_path).unlink(missing_ok=True)

    await state.clear()
