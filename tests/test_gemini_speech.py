"""Адаптер речи Gemini на подмене клиента; перекодирование — настоящим ffmpeg, без сети."""

from __future__ import annotations

import base64
import io
import shutil
import wave
from types import SimpleNamespace
from typing import Any, cast

import httpx2
import pytest
from google.genai._interactions_errors import APITimeoutError

from nordwaren.telegram.gemini_speech import GeminiTranscriber, GeminiVoice, OggOpus
from nordwaren.telegram.speech import SpeechUnavailable


def silent_wav(seconds: float = 0.5) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\x00\x00" * int(24000 * seconds))
    return buffer.getvalue()


class Interactions:
    def __init__(self, reply: Any) -> None:
        self.reply, self.calls = reply, []

    def create(self, **request: Any) -> Any:
        self.calls.append(request)
        return self.reply


def client(reply: Any) -> Any:
    return cast(Any, SimpleNamespace(interactions=Interactions(reply)))


def test_transcriber_sends_the_voice_and_returns_its_text() -> None:
    fake = client(SimpleNamespace(output_text="сколько чайников"))

    assert GeminiTranscriber(fake, "stt-model").transcribe(b"ogg", "audio/ogg") == "сколько чайников"
    audio = fake.interactions.calls[0]["input"][1]
    assert fake.interactions.calls[0]["generation_config"] == {"thinking_level": "minimal"}   # без рассуждения: быстрее в 3–4 раза
    assert fake.interactions.calls[0]["timeout"] == 20.0
    assert (audio["mime_type"], base64.b64decode(audio["data"])) == ("audio/ogg", b"ogg")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="нет ffmpeg")
def test_voice_is_spoken_in_the_chosen_voice_as_ogg_opus() -> None:
    fake = client(SimpleNamespace(output_audio=SimpleNamespace(data=base64.b64encode(silent_wav()).decode())))

    voice = GeminiVoice(fake, "tts-model", "Charon").synthesize("На складе 27 штук.")

    assert voice.startswith(b"OggS") and b"OpusHead" in voice[:200]
    assert fake.interactions.calls[0]["generation_config"] == {"speech_config": [{"voice": "Charon"}]}
    assert fake.interactions.calls[0]["timeout"] == 20.0     # без предела зависшая озвучка не отдала бы ответ никогда


class Hangs:
    def create(self, **request: Any) -> Any:
        raise APITimeoutError(request=httpx2.Request("POST", "https://example.invalid/interactions"))


def test_speech_that_hangs_past_the_limit_is_unavailable_not_silence() -> None:
    hanging = cast(Any, SimpleNamespace(interactions=Hangs()))

    with pytest.raises(SpeechUnavailable, match="озвучка"):
        GeminiVoice(hanging, "tts-model", "Charon").synthesize("На складе 27 штук.")
    with pytest.raises(SpeechUnavailable, match="распознавание"):
        GeminiTranscriber(hanging, "stt-model").transcribe(b"ogg", "audio/ogg")


def test_reply_without_sound_is_unavailable() -> None:
    with pytest.raises(SpeechUnavailable, match="без звука"):
        GeminiVoice(client(SimpleNamespace(output_audio=None)), "tts-model", "Charon").synthesize("текст")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="нет ffmpeg")
def test_broken_audio_is_unavailable_not_a_crash() -> None:
    with pytest.raises(SpeechUnavailable, match="ffmpeg"):
        OggOpus.from_wav(b"not a wav")
