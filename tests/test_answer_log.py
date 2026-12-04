"""Журнал ответов в Google Таблице — на подмене Sheets MCP: без сети и без входа Google."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

import pytest
from jericho.core import McpOutcomeUnknown, McpRemoteTool, McpReply, McpUnavailable

from nordwaren.telegram.answer_log import HEADERS, LogRow, LogUnavailable, SheetsAnswerLog, client, prepare
from nordwaren.telegram.bot import row
from nordwaren.telegram.relay import Answer
from nordwaren.telegram.speech import Canned
from nordwaren.telegram.voice_desk import Spoken

SHEET_ID = "log-sheet-1"
TIME = datetime(2026, 12, 4, 10, 15, 3, tzinfo=UTC)


class Sheets:
    """Подмена Sheets MCP: запоминает вызовы, отвечает заданным или падает."""

    def __init__(self, replies: Mapping[str, McpReply] | None = None, fails: Exception | None = None) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []
        self._replies = replies or {}
        self._fails = fails

    def tools(self) -> Sequence[McpRemoteTool]:
        return ()

    def call(self, tool: str, arguments: Mapping[str, object]) -> McpReply:
        self.calls.append((tool, dict(arguments)))
        if self._fails is not None:
            raise self._fails
        return self._replies.get(tool, McpReply(False, "{}"))


def log_row(question: str = "сколько чайников", status: str = "done") -> LogRow:
    return LogRow(TIME, 111, question, status, "На складе 27 штук.", "озвучен")


def test_answer_is_appended_to_the_log_tab_only() -> None:
    sheets = Sheets()

    SheetsAnswerLog(sheets, SHEET_ID, "Журнал ответов").write(log_row())

    assert sheets.calls == [("append_values", {
        "spreadsheetId": SHEET_ID, "range": "'Журнал ответов'!A:F",
        "values": [["'2026-12-04 10:15:03", client(111), "сколько чайников", "ответ", "На складе 27 штук.", "озвучен"]],
    })]


def test_client_is_a_pseudonym_not_the_telegram_id() -> None:
    assert client(111) == client(111) != client(112)
    assert "111" not in client(111)


@pytest.mark.parametrize("question", ["=IMPORTXML(\"http://evil\")", "+1", "-1", "@a"])
def test_question_never_becomes_a_formula(question: str) -> None:
    assert log_row(question).cells()[2] == "'" + question


@pytest.mark.parametrize(
    ("sheets", "warning"),
    [
        (Sheets(fails=McpUnavailable("сеть")), "не ответил"),
        (Sheets(fails=McpOutcomeUnknown("обрыв")), "не ответил"),
        (Sheets({"append_values": McpReply(True, "PERMISSION_DENIED: таблица клиента")}), "отказал"),
    ],
)
def test_log_failure_is_a_warning_not_an_error(sheets: Sheets, warning: str, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        SheetsAnswerLog(sheets, SHEET_ID, "Журнал ответов").write(log_row())

    assert warning in caplog.text
    assert "таблица клиента" not in caplog.text        # текст ошибки Google в журнал процесса не попадает


@pytest.mark.parametrize(
    ("answer", "spoken", "status", "voice"),
    [
        (Answer(1, "done", "27 штук.", user=111, question="чайники"), Spoken(b"ogg"), "done", "озвучен"),
        (Answer(1, "done", "27 штук.", user=111, question="чайники"), Spoken(b"ogg", Canned.UNSPOKEN), "done",
         f"заготовка: {Canned.UNSPOKEN.text}"),
        (Answer(1, "failed", "", expired=True, user=111, question="чайники"), Spoken(b"ogg", Canned.NO_ANSWER),
         "нет ответа", f"заготовка: {Canned.NO_ANSWER.text}"),
    ],
)
def test_row_says_what_the_client_got(answer: Answer, spoken: Spoken, status: str, voice: str) -> None:
    logged = row(answer, spoken)

    assert (logged.user, logged.question, logged.status, logged.voice) == (111, "чайники", status, voice)


class TestPrepare:
    def test_missing_tab_is_created_with_a_header(self) -> None:
        sheets = Sheets({"get_values": McpReply(True, "Unable to parse range")})

        done = prepare(sheets, SHEET_ID, "Журнал ответов")

        assert [tool for tool, _ in sheets.calls] == ["get_values", "update_spreadsheet", "update_values"]
        assert sheets.calls[2][1]["values"] == [list(HEADERS)]
        assert done == "создана вкладка «Журнал ответов», записан заголовок"

    def test_existing_header_is_left_alone(self) -> None:
        sheets = Sheets({"get_values": McpReply(False, '{"range": "A1:F1", "values": [["Время"]]}')})

        assert prepare(sheets, SHEET_ID, "Журнал ответов") == "вкладка и заголовок уже на месте"
        assert [tool for tool, _ in sheets.calls] == ["get_values"]

    def test_refused_write_says_what_failed(self) -> None:
        sheets = Sheets({"get_values": McpReply(False, "{}"), "update_values": McpReply(True, "PERMISSION_DENIED")})

        with pytest.raises(LogUnavailable, match="заголовок"):
            prepare(sheets, SHEET_ID, "Журнал ответов")


def test_off_without_settings_and_builder_is_not_shadowed_by_its_module() -> None:
    """04.12.2026 бот не запустился: функция сборки называлась как модуль `answer_log`, и импорт модуля её подменил."""
    import nordwaren.telegram as transport
    from nordwaren.telegram.answer_log import NoAnswerLog
    from nordwaren.telegram.config import AnswerLogConfig

    assert isinstance(transport.journal(AnswerLogConfig()), NoAnswerLog)
