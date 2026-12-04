"""Голос на входе и выходе: что услышали и чем ответить. Сетевые вызовы — здесь, поэтому транспорт зовёт их в потоке.

Каждый исход заканчивается голосовым: распознанный вопрос идёт ассистенту, всё остальное (тишина, слишком длинно,
сбой распознавания) — заготовленной записью; ответ ассистента озвучивается, а если озвучка упала — запись «ответ
готов, но озвучить не получилось», без подмены текстом.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from nordwaren.telegram.relay import Answer
from nordwaren.telegram.speech import Canned, CannedVoices, SpeechToText, SpeechUnavailable, TextToSpeech

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Heard:
    """Итог распознавания: вопрос для ассистента или заготовленный ответ, если вопроса нет."""

    question: str = ""
    canned: Canned | None = None


@dataclass(frozen=True, slots=True)
class Spoken:
    """Голосовое на ответ: озвученный ответ (`canned` пуст) или заготовка, ушедшая вместо него."""

    audio: bytes
    canned: Canned | None = None


class VoiceDesk:
    MIN_CHARS = 2              # короче — не вопрос: шум, «э», обрывок
    VOICE_MIME = "audio/ogg"   # голосовые Telegram — OGG/Opus
    SILENT_STATUSES = frozenset({"failed", "stopped"})   # сбой ассистента клиенту не зачитывается: у него своя запись

    def __init__(self, stt: SpeechToText, tts: TextToSpeech, canned: CannedVoices, max_seconds: int) -> None:
        self._stt = stt
        self._tts = tts
        self._canned = canned
        self._max_seconds = max_seconds

    def hear(self, audio: bytes, duration: int) -> Heard:
        if duration > self._max_seconds:
            return Heard(canned=Canned.TOO_LONG)
        if not audio or duration <= 0:
            return Heard(canned=Canned.SILENCE)
        try:
            text = self._stt.transcribe(audio, self.VOICE_MIME).strip()
        except SpeechUnavailable as error:
            logger.warning("stt_unavailable: %s", error)
            return Heard(canned=Canned.FAILED)
        if len(text) < self.MIN_CHARS:
            return Heard(canned=Canned.SILENCE)
        return Heard(question=text)

    def speak(self, answer: Answer) -> Spoken:
        """Голосовое на ответ ассистента."""
        if answer.expired:
            return self._instead(Canned.NO_ANSWER)
        if answer.status in self.SILENT_STATUSES or not answer.text:
            return self._instead(Canned.FAILED)
        try:
            return Spoken(self._tts.synthesize(answer.text))
        except SpeechUnavailable as error:
            logger.warning("tts_unavailable: %s", error)
            return self._instead(Canned.UNSPOKEN)

    def _instead(self, canned: Canned) -> Spoken:
        return Spoken(self._canned[canned], canned)

    def canned(self, canned: Canned) -> bytes:
        return self._canned[canned]
