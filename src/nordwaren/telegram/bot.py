"""Telegram: голосовое — вопрос ассистенту, его ответ — голосовым на это сообщение. Логика — в `Relay` и `VoiceDesk`.

Отвечает только пользователям из списка: каждое поручение тратит модель. Всё, что не голосовое (текст, фото,
`/start`), получает заготовленное «запишите вопрос голосом» — тоже голосом. Пока ассистент думает, в чате горит
«записывает голосовое…». Распознавание и озвучка — сетевые вызовы, поэтому идут в потоке, не держа приём.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from datetime import datetime, timedelta

from telegram import ReplyParameters, Update
from telegram.constants import ChatAction
from telegram.error import Conflict, NetworkError, TelegramError
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from nordwaren.telegram.answer_log import AnswerLog, LogRow, NoAnswerLog
from nordwaren.telegram.relay import Answer, Relay
from nordwaren.telegram.speech import Canned
from nordwaren.telegram.voice_desk import Spoken, VoiceDesk

log = logging.getLogger(__name__)


class VoiceBot:
    POLL = 0.5                # секунд: как часто смотреть в ящик ответов
    RECORDING_EVERY = 4.0     # Telegram гасит «записывает…» через 5 секунд — обновляем раньше

    def __init__(
        self, relay: Relay, desk: VoiceDesk, users: frozenset[int], log: AnswerLog | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._relay = relay
        self._desk = desk
        self._users = users
        self._log = log or NoAnswerLog()
        self._clock = clock
        self._shown: dict[int, float] = {}       # чат → когда последний раз показали «записывает…»

    async def on_voice(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message, user, chat = update.message, update.effective_user, update.effective_chat
        if message is None or message.voice is None or user is None or chat is None or not self._allows(user.id):
            return
        await self._recording(context, chat.id)
        try:
            audio = bytes(await (await message.voice.get_file()).download_as_bytearray())
        except TelegramError as error:
            log.warning("Не удалось скачать голосовое из чата %s: %s", chat.id, error)
            await self._send(context, chat.id, self._desk.canned(Canned.FAILED), message.message_id)
            return
        heard = await asyncio.to_thread(self._desk.hear, audio, seconds(message.voice.duration))
        if heard.canned is not None:
            await self._send(context, chat.id, self._desk.canned(heard.canned), message.message_id)
            return
        self._relay.accept(user.id, chat.id, message.message_id, heard.question)
        log.info("Вопрос из чата %s: %d знаков", chat.id, len(heard.question))

    async def on_other(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Не голосовое — просьба записать вопрос голосом, тоже голосом."""
        message, user, chat = update.message, update.effective_user, update.effective_chat
        if message is None or user is None or chat is None or not self._allows(user.id):
            return
        await self._send(context, chat.id, self._desk.canned(Canned.NOT_VOICE), message.message_id)

    async def deliver(self, context: ContextTypes.DEFAULT_TYPE) -> None:
        for answer in self._relay.collect():
            spoken = await asyncio.to_thread(self._desk.speak, answer)
            await self._send(context, answer.chat, spoken.audio, answer.reply_to)
            # После отправки: клиент журнал не ждёт.
            await asyncio.to_thread(self._log.write, row(answer, spoken))
        for chat in self._relay.waiting():
            await self._recording(context, chat)

    def register(self, app: Application) -> None:
        app.add_handler(MessageHandler(filters.VOICE, self.on_voice))
        app.add_handler(MessageHandler(~filters.VOICE & ~filters.UpdateType.EDITED, self.on_other))
        if app.job_queue is None:
            raise RuntimeError("нужен python-telegram-bot[job-queue]: ответы ассистента забирает фоновая задача")
        app.job_queue.run_repeating(self.deliver, interval=self.POLL, first=self.POLL)
        app.add_error_handler(on_error)

    def _allows(self, user: int) -> bool:
        if user in self._users:
            return True
        log.warning("Не из списка пользователей: id=%s — без ответа", user)
        return False

    async def _recording(self, context: ContextTypes.DEFAULT_TYPE, chat: int) -> None:
        now = self._clock()
        if now - self._shown.get(chat, float("-inf")) < self.RECORDING_EVERY:
            return
        self._shown[chat] = now
        try:
            await context.bot.send_chat_action(chat, ChatAction.RECORD_VOICE)
        except TelegramError as error:
            log.warning("Не удалось показать «записывает…» в чате %s: %s", chat, error)

    async def _send(self, context: ContextTypes.DEFAULT_TYPE, chat: int, voice: bytes, reply_to: int | None) -> None:
        """Ответом на голосовое; если его уже нет — просто в чат. Сбой Telegram не роняет бота."""
        reply = ReplyParameters(reply_to, allow_sending_without_reply=True) if reply_to is not None else None
        self._shown.pop(chat, None)
        try:
            await context.bot.send_voice(chat, voice, reply_parameters=reply)
        except TelegramError as error:
            log.error("Не удалось отправить голосовое в чат %s: %s", chat, error)
            return
        log.info("Голосовое в чат %s: %d байт", chat, len(voice))


def row(answer: Answer, spoken: Spoken) -> LogRow:
    voice = "озвучен" if spoken.canned is None else f"заготовка: {spoken.canned.text}"
    status = "нет ответа" if answer.expired else answer.status
    return LogRow(datetime.now().astimezone(), answer.user, answer.question, status, answer.text, voice)


def seconds(duration: int | timedelta) -> int:
    """PTB 22 отдаёт длительность числом или `timedelta` — в зависимости от настройки; нужны секунды."""
    return int(duration.total_seconds()) if isinstance(duration, timedelta) else duration


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Ошибка Telegram — одна строка в журнале, а не трассировка."""
    error = context.error
    if isinstance(error, Conflict):
        log.error("Telegram: этот токен опрашивает другой экземпляр бота — останови второй (%s)", error)
    elif isinstance(error, NetworkError):
        log.warning("Telegram недоступен: %s", error)
    else:
        log.exception("Сбой обработки сообщения", exc_info=error)
