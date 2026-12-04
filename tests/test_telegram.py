"""Telegram-транспорт на подменах: без сети, распознавания, озвучки и ассистента — только папка обмена."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from jericho.core.services.mailbox import Mailbox

from nordwaren.telegram.answer_log import LogRow
from nordwaren.telegram.bot import VoiceBot
from nordwaren.telegram.relay import Answer, Relay
from nordwaren.telegram.speech import Canned, CannedVoices, SpeechUnavailable
from nordwaren.telegram.voice_desk import Spoken, VoiceDesk

USER, CHAT, MESSAGE = 111, 222, 333


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class Stt:
    def __init__(self, text: str = "сколько у вас электрочайников", fails: bool = False) -> None:
        self.text, self.fails, self.heard = text, fails, []

    def transcribe(self, audio: bytes, mime: str) -> str:
        self.heard.append((audio, mime))
        if self.fails:
            raise SpeechUnavailable("лимит")
        return self.text


class Tts:
    def __init__(self, fails: bool = False) -> None:
        self.fails, self.said = fails, []

    def synthesize(self, text: str) -> bytes:
        if self.fails:
            raise SpeechUnavailable("сеть")
        self.said.append(text)
        return f"tts:{text}".encode()


@dataclass
class ListLog:
    rows: list[LogRow]

    def write(self, row: LogRow) -> None:
        self.rows.append(row)


def canned() -> CannedVoices:
    return CannedVoices({item: f"canned:{item.value}".encode() for item in Canned})


@pytest.fixture
def boxes(tmp_path: Path) -> tuple[Mailbox, Mailbox]:
    return Mailbox(tmp_path / "inbox"), Mailbox(tmp_path / "outbox")


def answer_to(outbox: Mailbox, inbox: Mailbox, **fields: object) -> None:
    """Ассистент отвечает на последний запрос из ящика — как `nordwaren answer`."""
    request = Mailbox.read(inbox.waiting()[-1])
    outbox.post({"id": request["id"], "user": request["user"], "chat": request["chat"], **fields})


class TestRelay:
    def test_question_goes_to_the_inbox_and_the_answer_comes_back_to_its_voice(self, boxes: tuple[Mailbox, Mailbox]) -> None:
        inbox, outbox = boxes
        relay = Relay(inbox, outbox, answer_timeout=60)

        relay.accept(USER, CHAT, MESSAGE, "сколько чайников")
        request = Mailbox.read(inbox.waiting()[0])
        answer_to(outbox, inbox, status="done", title="На складе 27 штук.", text="")

        assert (request["user"], request["chat"], request["text"]) == (USER, CHAT, "сколько чайников")
        assert relay.collect() == [Answer(CHAT, "done", "На складе 27 штук.", MESSAGE, user=USER, question="сколько чайников")]
        assert relay.waiting() == []

    def test_no_answer_in_time_is_expired(self, boxes: tuple[Mailbox, Mailbox]) -> None:
        clock = Clock()
        relay = Relay(*boxes, answer_timeout=60, clock=clock)
        relay.accept(USER, CHAT, MESSAGE, "сколько чайников")

        clock.now = 59
        assert relay.collect() == [] and relay.waiting() == [CHAT]
        clock.now = 60
        assert relay.collect() == [Answer(CHAT, "failed", "", MESSAGE, expired=True, user=USER, question="сколько чайников")]

    def test_message_without_request_and_broken_file_are_skipped(self, boxes: tuple[Mailbox, Mailbox]) -> None:
        inbox, outbox = boxes
        relay = Relay(inbox, outbox, answer_timeout=60)
        outbox.post({"to": "owner", "status": "done", "title": "сводка"})
        broken = outbox.post({})
        broken.write_text("не json", encoding="utf-8")

        assert relay.collect() == []
        assert outbox.waiting() == [] and len(list((outbox.root / "rejected").iterdir())) == 1


class TestVoiceDesk:
    def desk(self, stt: Stt | None = None, tts: Tts | None = None) -> VoiceDesk:
        return VoiceDesk(stt or Stt(), tts or Tts(), canned(), max_seconds=60)

    def test_speech_becomes_a_question(self) -> None:
        stt = Stt(" сколько чайников ")
        heard = self.desk(stt).hear(b"ogg", 3)

        assert (heard.question, heard.canned) == ("сколько чайников", None)
        assert stt.heard == [(b"ogg", "audio/ogg")]

    @pytest.mark.parametrize(
        ("stt", "audio", "duration", "canned_reply"),
        [
            (Stt(""), b"ogg", 2, Canned.SILENCE),           # речи в записи нет
            (Stt("э"), b"ogg", 1, Canned.SILENCE),           # обрывок, не вопрос
            (Stt(), b"", 0, Canned.SILENCE),                 # пустое голосовое — без распознавания
            (Stt(), b"ogg", 61, Canned.TOO_LONG),            # длиннее минуты — без распознавания
            (Stt(fails=True), b"ogg", 3, Canned.FAILED),     # распознавание недоступно
        ],
    )
    def test_no_question_gets_a_canned_voice(self, stt: Stt, audio: bytes, duration: int, canned_reply: Canned) -> None:
        assert self.desk(stt).hear(audio, duration).canned is canned_reply

    def test_answer_is_spoken(self) -> None:
        tts = Tts()
        voice = self.desk(tts=tts).speak(Answer(CHAT, "refused", "Я отвечаю только про склад и доставку."))

        assert voice == Spoken("tts:Я отвечаю только про склад и доставку.".encode())

    @pytest.mark.parametrize(
        ("answer", "tts", "canned_reply"),
        [
            (Answer(CHAT, "failed", "", expired=True), Tts(), Canned.NO_ANSWER),
            (Answer(CHAT, "failed", "Не получилось ответить — подробности в журнале ассистента"), Tts(), Canned.FAILED),
            (Answer(CHAT, "done", ""), Tts(), Canned.FAILED),
            (Answer(CHAT, "done", "На складе 27 штук."), Tts(fails=True), Canned.UNSPOKEN),
        ],
    )
    def test_failures_end_with_a_canned_voice(self, answer: Answer, tts: Tts, canned_reply: Canned) -> None:
        assert self.desk(tts=tts).speak(answer) == Spoken(f"canned:{canned_reply.value}".encode(), canned_reply)

    def test_transport_does_not_start_without_every_canned_voice(self, tmp_path: Path) -> None:
        (tmp_path / "silence.ogg").write_bytes(b"ogg")

        with pytest.raises(RuntimeError, match="not_voice"):
            CannedVoices.load(tmp_path)


@dataclass
class FakeBot:
    voices: list[tuple[int, bytes, int | None]] = field(default_factory=list)
    actions: list[int] = field(default_factory=list)

    async def send_voice(self, chat: int, voice: bytes, reply_parameters: Any = None) -> None:
        self.voices.append((chat, voice, reply_parameters.message_id if reply_parameters else None))

    async def send_chat_action(self, chat: int, action: str) -> None:
        self.actions.append(chat)


def update(user: int = USER, voice: bytes | None = b"ogg", duration: int = 3) -> Any:
    async def download() -> bytearray:
        return bytearray(voice or b"")

    async def get_file() -> Any:
        return SimpleNamespace(download_as_bytearray=download)

    recording = SimpleNamespace(duration=duration, get_file=get_file) if voice is not None else None
    message = SimpleNamespace(voice=recording, message_id=MESSAGE)
    return SimpleNamespace(message=message, effective_user=SimpleNamespace(id=user), effective_chat=SimpleNamespace(id=CHAT))


class TestVoiceBot:
    @pytest.fixture
    def journal(self) -> list[LogRow]:
        return []

    @pytest.fixture
    def parts(self, boxes: tuple[Mailbox, Mailbox], journal: list[LogRow]) -> tuple[VoiceBot, FakeBot, Mailbox, Mailbox]:
        inbox, outbox = boxes
        bot = VoiceBot(Relay(inbox, outbox, 60), VoiceDesk(Stt(), Tts(), canned(), 60), frozenset({USER}), ListLog(journal))
        return bot, FakeBot(), inbox, outbox

    def test_voice_question_is_answered_with_a_voice_reply(self, parts: tuple[VoiceBot, FakeBot, Mailbox, Mailbox]) -> None:
        bot, telegram, inbox, outbox = parts
        context = cast(Any, SimpleNamespace(bot=telegram))

        asyncio.run(bot.on_voice(update(), context))
        answer_to(outbox, inbox, status="done", title="Чайник электрический: на складе 27 штук.", text="")
        asyncio.run(bot.deliver(context))

        assert telegram.voices == [(CHAT, "tts:Чайник электрический: на складе 27 штук.".encode(), MESSAGE)]
        assert telegram.actions == [CHAT]          # «записывает…», пока ассистент думает

    def test_every_answer_is_logged_after_the_voice_is_sent(
        self, parts: tuple[VoiceBot, FakeBot, Mailbox, Mailbox], journal: list[LogRow]
    ) -> None:
        bot, telegram, inbox, outbox = parts
        context = cast(Any, SimpleNamespace(bot=telegram))

        asyncio.run(bot.on_voice(update(), context))
        answer_to(outbox, inbox, status="done", title="На складе 27 штук.", text="")
        asyncio.run(bot.deliver(context))

        [row] = journal
        assert (row.user, row.question, row.status, row.answer, row.voice) == (
            USER, "сколько у вас электрочайников", "done", "На складе 27 штук.", "озвучен",
        )

    def test_silence_and_text_are_answered_with_canned_voices(self, parts: tuple[VoiceBot, FakeBot, Mailbox, Mailbox]) -> None:
        bot, telegram, inbox, _ = parts
        context = cast(Any, SimpleNamespace(bot=telegram))

        asyncio.run(bot.on_voice(update(voice=b"", duration=0), context))
        asyncio.run(bot.on_other(update(voice=None), context))

        assert [voice for _, voice, _ in telegram.voices] == [b"canned:silence", b"canned:not_voice"]
        assert inbox.waiting() == []               # ассистента не звали

    def test_stranger_gets_nothing_and_reaches_no_one(self, parts: tuple[VoiceBot, FakeBot, Mailbox, Mailbox]) -> None:
        bot, telegram, inbox, _ = parts
        context = cast(Any, SimpleNamespace(bot=telegram))

        asyncio.run(bot.on_voice(update(user=999), context))
        asyncio.run(bot.on_other(update(user=999, voice=None), context))

        assert telegram.voices == [] and inbox.waiting() == []


def test_assistant_side_of_the_exchange_reads_the_request_and_its_reply_reaches_the_chat(boxes: tuple[Mailbox, Mailbox]) -> None:
    """Контракт с модулем `inbox` каркаса: его разбор запроса и его форма ответа — те, что ждёт бот."""
    from jericho.core import AgentReply, ReplyStatus
    from jericho.modules.inbox.entities import Request

    inbox, outbox = boxes
    relay = Relay(inbox, outbox, answer_timeout=60)
    relay.accept(USER, CHAT, MESSAGE, "сколько чайников")

    request = Request.parse(Mailbox.read(inbox.waiting()[0]))
    outbox.post(request.reply(AgentReply(ReplyStatus.DONE, "Чайник электрический 1.7л: на складе 27 штук.")))

    assert (request.user, request.text) == (str(USER), "сколько чайников")
    assert relay.collect() == [
        Answer(CHAT, "done", "Чайник электрический 1.7л: на складе 27 штук.", MESSAGE, user=USER, question="сколько чайников")
    ]
