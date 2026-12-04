"""Журнал ответов в Google Таблице: после каждого ответа клиенту — строка во вкладке журнала.

Пишет код транспорта, а не модель: у модели ручек записи нет. Запись идёт по своему входу Google с правом записи
(`log-login`), а склад читается прежним входом только на чтение. Код вызывает один инструмент Sheets MCP —
`append_values` — и только в заданную вкладку. Сбой журнала клиенту не мешает: голосовое уже отправлено.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from jericho.core import McpConnection, McpOutcomeUnknown, McpReply, McpUnavailable

log = logging.getLogger(__name__)

HEADERS = ("Время", "Клиент", "Вопрос", "Статус", "Ответ", "Голос")
STATUSES = {"done": "ответ", "refused": "отказ", "failed": "сбой", "stopped": "остановлен"}
FORMULA_START = ("=", "+", "-", "@")     # такую ячейку таблица приняла бы за формулу — вопрос клиента формулой не станет


@dataclass(frozen=True, slots=True)
class LogRow:
    time: datetime
    user: int
    question: str
    status: str
    answer: str
    voice: str              # «озвучен» или какая заготовка ушла вместо озвучки

    def cells(self) -> list[str]:
        status = STATUSES.get(self.status, self.status)
        # Время — текстом («'»): иначе таблица распознаёт дату и показывает номер дня, «46360,47544» (04.12.2026).
        when = "'" + self.time.strftime("%Y-%m-%d %H:%M:%S")
        return [when, *(plain(cell) for cell in (client(self.user), self.question, status, self.answer, self.voice))]


class AnswerLog(Protocol):
    def write(self, row: LogRow) -> None:
        """Записать строку; сбой — запись в журнал процесса, не исключение: клиенту ответ уже ушёл."""
        ...


class NoAnswerLog:
    """Журнал в таблице не настроен (`[answer_log]` в telegram.toml): бот работает как раньше."""

    def write(self, row: LogRow) -> None:
        return None


class SheetsAnswerLog:
    def __init__(self, connection: McpConnection, spreadsheet_id: str, sheet: str) -> None:
        self._connection = connection
        self._spreadsheet_id = spreadsheet_id
        self._range = tab(sheet) + "!A:F"

    def write(self, row: LogRow) -> None:
        arguments = {"spreadsheetId": self._spreadsheet_id, "range": self._range, "values": [row.cells()]}
        try:
            reply = self._connection.call("append_values", arguments)
        except (McpUnavailable, McpOutcomeUnknown) as error:
            log.warning("Журнал ответов: Sheets MCP не ответил — %s", error)
            return
        if reply.is_error:
            # Текст ошибки Google в журнал процесса не пишем: в нём может быть содержимое таблицы.
            log.warning("Журнал ответов: Sheets MCP отказал в записи — проверьте вход `nordwaren-telegram log-login`")


class LogUnavailable(RuntimeError):
    """Вкладку журнала не подготовить: нет входа, прав или таблицы."""


def prepare(connection: McpConnection, spreadsheet_id: str, sheet: str) -> str:
    """Для команды входа: вкладка журнала есть и с заголовком. Возвращает, что сделано. Ручкой модели не бывает."""
    done = []
    header = tab(sheet) + "!A1:F1"
    first = _call(connection, "get_values", {"spreadsheetId": spreadsheet_id, "range": header})
    if first.is_error:           # вкладки нет — Sheets не находит диапазон
        _checked(_call(connection, "update_spreadsheet", {
            "spreadsheetId": spreadsheet_id, "requests": [{"addSheet": {"properties": {"title": sheet}}}],
        }), f"не удалось создать вкладку «{sheet}»")
        done.append(f"создана вкладка «{sheet}»")
    if first.is_error or '"values"' not in first.text:
        _checked(_call(connection, "update_values", {
            "spreadsheetId": spreadsheet_id, "range": header, "values": [list(HEADERS)],
        }), "не удалось записать заголовок")
        done.append("записан заголовок")
    return ", ".join(done) or "вкладка и заголовок уже на месте"


def _call(connection: McpConnection, tool: str, arguments: dict[str, object]) -> McpReply:
    try:
        return connection.call(tool, arguments)
    except (McpUnavailable, McpOutcomeUnknown) as error:
        raise LogUnavailable(f"Sheets MCP не ответил: {error}") from error


def _checked(reply: McpReply, failed: str) -> None:
    if reply.is_error:
        raise LogUnavailable(f"{failed}: {reply.text[:300]}")


def tab(sheet: str) -> str:
    """Имя вкладки для A1-нотации: в кавычках, кавычка внутри удваивается."""
    return "'" + sheet.replace("'", "''") + "'"


def client(user: int) -> str:
    """Псевдоним вместо Telegram ID: в таблице видно, что вопросы от одного клиента, но не кто он."""
    return "клиент " + hashlib.sha256(str(user).encode()).hexdigest()[:6]


def plain(cell: str) -> str:
    return "'" + cell if cell.startswith(FORMULA_START) else cell
