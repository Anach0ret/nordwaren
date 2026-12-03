"""Речь через Gemini (решение владельца 02.12.2026: бесплатно, ключ уже есть): распознавание и озвучка.

Обе стороны — Interactions API (`client.interactions`, google-genai ≥ 2.25): так их описывает документация Gemini
на 02.12.2026. Озвучка отдаёт WAV 24 кГц, а голосовое Telegram — OGG/Opus: перекодирует ffmpeg.
"""

from __future__ import annotations

import base64
import subprocess
from typing import cast

from google import genai

# Общий класс ошибок Interactions API (сеть, статус, разбор ответа) SDK пока не открывает публично — только здесь.
from google.genai._interactions_errors import GeminiNextGenAPIClientError
from google.genai.interactions import Interaction

from nordwaren.telegram.speech import SpeechUnavailable

TRANSCRIBE = (
    "Запиши дословно, что сказано в аудио, по-русски, одной строкой, без комментариев и кавычек. "
    "Если речи нет или она неразборчива — ответь пустой строкой."
)
# Расшифровке рассуждение не нужно: по умолчанию модель «думает», и 8 секунд речи распознаются 13–19 с,
# с "minimal" — около 4 с, текст тот же (замер 03.12.2026).
NO_THINKING = {"thinking_level": "minimal"}
# Предел на один запрос: без него зависший запрос держит голосовой ответ сколько угодно. Обычный запрос — 2–6 с;
# сбой сервера SDK повторяет сам (RETRY в telegram/__init__.py), не вышло — заготовка «не удалось озвучить».
TIMEOUT = 20.0


def single(reply: object) -> Interaction:
    """С `stream=False` SDK отдаёт один ответ, но перегрузки `create` не узнают запрос из обычных словарей и
    обещают «ответ или поток» — сужаем тип здесь, а не проверкой: подмены в тестах — не `Interaction`."""
    return cast(Interaction, reply)


class GeminiTranscriber:
    def __init__(self, client: genai.Client, model: str) -> None:
        self._client = client
        self._model = model

    def transcribe(self, audio: bytes, mime: str) -> str:
        audio_part = {"type": "audio", "data": base64.b64encode(audio).decode("ascii"), "mime_type": mime}
        try:
            interaction = single(self._client.interactions.create(
                model=self._model, input=[{"type": "text", "text": TRANSCRIBE}, audio_part],
                generation_config=NO_THINKING, stream=False, timeout=TIMEOUT,
            ))
        except GeminiNextGenAPIClientError as error:
            raise SpeechUnavailable(f"распознавание Gemini ({self._model}): {error}") from error
        return interaction.output_text or ""


class GeminiVoice:
    def __init__(self, client: genai.Client, model: str, voice: str, style: str = "") -> None:
        self._client = client
        self._model = model
        self._voice = voice
        self._style = style

    def synthesize(self, text: str) -> bytes:
        return OggOpus.from_wav(self._wav(text))

    def _wav(self, text: str) -> bytes:
        styled = {"annotations": [{"type": "speech_metadata", "style": self._style}]} if self._style else {}
        try:
            interaction = single(self._client.interactions.create(
                model=self._model,
                input=[{"type": "user_input", "content": [{"type": "text", "text": text, **styled}]}],
                response_format={"type": "audio"},
                generation_config={"speech_config": [{"voice": self._voice}]},
                stream=False, timeout=TIMEOUT,
            ))
        except GeminiNextGenAPIClientError as error:
            raise SpeechUnavailable(f"озвучка Gemini ({self._model}): {error}") from error
        audio = interaction.output_audio
        if audio is None or not audio.data:
            raise SpeechUnavailable(f"озвучка Gemini ({self._model}): ответ без звука")
        return base64.b64decode(audio.data)


class OggOpus:
    """WAV → OGG/Opus для голосового Telegram: моно, 48 кГц, 32 кбит/с — речи достаточно."""

    COMMAND = ("ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "32k", "-f", "ogg", "pipe:1")
    TIMEOUT = 30

    @classmethod
    def from_wav(cls, wav: bytes) -> bytes:
        try:
            done = subprocess.run(cls.COMMAND, input=wav, capture_output=True, timeout=cls.TIMEOUT, check=True)
        except FileNotFoundError as error:
            raise SpeechUnavailable("нет ffmpeg: поставь его (sudo apt install ffmpeg)") from error
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise SpeechUnavailable(f"ffmpeg не перекодировал звук: {error}") from error
        if not done.stdout:
            raise SpeechUnavailable("ffmpeg вернул пустой звук")
        return done.stdout
