"""Состояния диалога пользователя с ботом."""

from aiogram.fsm.state import State, StatesGroup


class VideoStates(StatesGroup):
    """Описывает этапы взаимодействия пользователя с ботом."""

    waiting_for_video = State()
    waiting_for_timestamp = State()
    waiting_for_style = State()
    processing = State()
