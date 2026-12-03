"""Речь: что транспорту нужно от распознавания и озвучки, и заранее записанные голосовые на известные исходы.

Распознавание (STT) и озвучка (TTS) — внешние сервисы, поэтому здесь только порты: адаптер поставщика встаёт за
ними, тесты подставляют подмены. Голос нужен на любой исход (требование П14): тишина, не голосовое, сбой — тоже
голосом, а когда сломалась сама озвучка, отвечает запись, сделанная заранее.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import Protocol


class SpeechUnavailable(RuntimeError):
    """Сервис речи не ответил или ответил не тем: сеть, ключ, лимит, пустой звук."""


class SpeechToText(Protocol):
    def transcribe(self, audio: bytes, mime: str) -> str:
        """Текст голосового; пустая строка — речи в записи нет. Сбой — `SpeechUnavailable`."""
        ...


class TextToSpeech(Protocol):
    def synthesize(self, text: str) -> bytes:
        """Голосовое для Telegram: OGG/Opus. Сбой — `SpeechUnavailable`."""
        ...


class Canned(StrEnum):
    """Заранее записанные ответы. Текст — то, что звучит в записи; файл — `voices/<имя>.ogg`."""

    SILENCE = "silence"
    NOT_VOICE = "not_voice"
    TOO_LONG = "too_long"
    FAILED = "failed"
    NO_ANSWER = "no_answer"
    UNSPOKEN = "unspoken"

    @property
    def text(self) -> str:
        return CANNED_TEXT[self]


CANNED_TEXT: Mapping[Canned, str] = {
    Canned.SILENCE: "Не удалось расслышать вопрос. Повторите, пожалуйста, голосом, что нужно узнать.",
    Canned.NOT_VOICE: "Я отвечаю на голосовые сообщения. Запишите, пожалуйста, вопрос голосом.",
    Canned.TOO_LONG: "Сообщение слишком длинное. Задайте, пожалуйста, один короткий вопрос.",
    Canned.FAILED: "Извините, сейчас не получилось ответить. Попробуйте ещё раз чуть позже.",
    Canned.NO_ANSWER: "Ответ задерживается. Задайте, пожалуйста, вопрос ещё раз чуть позже.",
    Canned.UNSPOKEN: "Ответ готов, но озвучить его сейчас не получилось. Повторите вопрос чуть позже.",
}


class CannedVoices:
    """Записи на известные исходы. Нет хоть одной — транспорт не стартует: молчать в ответ нельзя."""

    def __init__(self, voices: Mapping[Canned, bytes]) -> None:
        missing = [canned.value for canned in Canned if not voices.get(canned)]
        if missing:
            raise RuntimeError(f"нет заготовленных голосовых: {', '.join(missing)} — запиши их: nordwaren-telegram voices")
        self._voices = dict(voices)

    @classmethod
    def load(cls, folder: Path) -> CannedVoices:
        return cls({canned: path.read_bytes() for canned in Canned if (path := folder / f"{canned.value}.ogg").is_file()})

    def __getitem__(self, canned: Canned) -> bytes:
        return self._voices[canned]
