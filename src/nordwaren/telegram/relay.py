"""Пересылка между чатом и ассистентом — без Telegram и без сети: на входе простые значения, на выходе — ответы.

Распознанный вопрос становится запросом в ящике ассистента (`inbox/`), ответ ассистента (`outbox/`) — ответом в тот
же чат на то же голосовое. Не дождались ответа за `answer_timeout` — ответ «не дождались» (`expired`).
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from jericho.core.services.mailbox import Mailbox, MailboxError


@dataclass(frozen=True, slots=True)
class Answer:
    """Что сказать в чат: статус ассистента (`done`, `refused`, `failed`…) и реплика. `expired` — ассистент не ответил.
    `user` и `question` — кто и о чем спросил: для журнала ответов."""

    chat: int
    status: str
    text: str
    reply_to: int | None = None
    expired: bool = False
    user: int = 0
    question: str = ""


@dataclass(frozen=True, slots=True)
class Pending:
    chat: int
    message: int         # голосовое пользователя: ответ придёт на него
    since: float
    user: int
    question: str


class Relay:
    def __init__(self, inbox: Mailbox, outbox: Mailbox, answer_timeout: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._inbox = inbox
        self._outbox = outbox
        self._answer_timeout = answer_timeout
        self._clock = clock
        self._pending: dict[str, Pending] = {}

    def accept(self, user: int, chat: int, message: int, text: str) -> None:
        """Распознанный вопрос — запросом в ящик ассистента."""
        request = uuid.uuid4().hex
        self._inbox.post({"id": request, "user": user, "chat": chat, "text": text, "time": time.time()})
        self._pending[request] = Pending(chat, message, self._clock(), user, text)

    def waiting(self) -> list[int]:
        """Чаты, где ждут ответа: там горит «записывает голосовое…»."""
        return sorted({pending.chat for pending in self._pending.values()})

    def collect(self) -> list[Answer]:
        """Ответы ассистента и «не дождались» тем, кто ждёт слишком долго."""
        answers: list[Answer] = []
        for path in self._outbox.waiting():
            taken = self._outbox.take(path)
            if taken is None:
                continue
            try:
                message = Mailbox.read(taken)
            except MailboxError as error:
                self._outbox.reject(taken, str(error))      # испорченное — в сторону, доставку не роняет
                continue
            answer = self._answer(message)
            Mailbox.done(taken)
            if answer is not None:
                answers.append(answer)
        return answers + self._expired()

    def _answer(self, message: Mapping[str, object]) -> Answer | None:
        """Ответ на запрос — в его чат; без запроса (сводки и т. п.) голосовому ассистенту не положены — пропуск."""
        pending = self._pending.pop(str(message.get("id")), None)
        if pending is None:
            return None
        title, text = str(message.get("title") or ""), str(message.get("text") or "")
        status = str(message.get("status") or "")
        return Answer(pending.chat, status, f"{title} {text}".strip(), pending.message, user=pending.user, question=pending.question)

    def _expired(self) -> list[Answer]:
        now = self._clock()
        late = [request for request, pending in self._pending.items() if now - pending.since >= self._answer_timeout]
        return [
            Answer(pending.chat, "failed", "", pending.message, expired=True, user=pending.user, question=pending.question)
            for pending in map(self._pending.pop, late)
        ]
