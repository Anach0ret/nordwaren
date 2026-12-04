"""Telegram-транспорт Nordwaren — отдельный процесс рядом с ассистентом; общая у них только папка обмена.

    голосовое ─► распознавание ─► exchange/inbox ─► nordwaren inbox (каркас) ─► модель и ручки
    голосовое ◄─ озвучка      ◄─ exchange/outbox ◄─ ответ

`nordwaren-telegram` — бот; `nordwaren-telegram voices` — записать заготовленные голосовые (тишина, не голос, сбой);
`nordwaren-telegram log-login` — вход Google с правом записи для журнала ответов и подготовка его вкладки.
Здесь — единственная точка сборки: настройки, ключи и поставщики речи собираются только в этом файле.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from jericho.core import McpAccess

    from nordwaren.telegram.answer_log import AnswerLog
    from nordwaren.telegram.config import AnswerLogConfig
    from nordwaren.telegram.gemini_speech import GeminiTranscriber, GeminiVoice

VOICES = Path(__file__).parent / "voices"
# Повтор — только при сбое сервера. 429 (лимит бесплатного уровня, у озвучки — 10 запросов в день) SDK иначе повторяет,
# выжидая Retry-After — 03.12.2026 это 10 часов, и бот молчал. Без повтора лимит сразу даёт заготовку «не удалось озвучить».
RETRY: dict[str, Any] = {"attempts": 2, "http_status_codes": [500, 502, 503, 504]}
# Журнал ответов пишет свой вход Google — с правом записи; склад читает прежний вход только на чтение (`sheets-login`).
SHEETS_MCP = "https://sheetsmcp.googleapis.com/mcp/v1self"
SHEETS_WRITE = "https://www.googleapis.com/auth/spreadsheets"
LOG_TOKEN = "google_sheets_log"
LOG_TIMEOUT = 10.0       # секунд: журнал пишется после отправки голосового, но следующий ответ его ждёт


def main() -> None:
    parser = argparse.ArgumentParser(prog="nordwaren-telegram", description="голосовой Telegram-бот Nordwaren")
    parser.add_argument("action", nargs="?", choices=("run", "voices", "log-login"), default="run",
                        help="run — бот (по умолчанию); voices — записать заготовленные голосовые; "
                             "log-login — вход Google для журнала ответов")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # Иначе строкой — каждый опрос Telegram (с токеном в адресе), запрос к Gemini и проход доставки раз в полсекунды.
    for chatty in ("httpx", "httpx2", "apscheduler"):
        logging.getLogger(chatty).setLevel(logging.WARNING)
    # Пока идёт озвучка (секунды), следующий проход доставки пропускается — штатно, а не предупреждение каждые 0,5 с.
    logging.getLogger("apscheduler.scheduler").setLevel(logging.ERROR)
    try:
        if args.action == "voices":
            record_voices()
        elif args.action == "log-login":
            log_login()
        else:
            run()
    except RuntimeError as error:
        raise SystemExit(str(error)) from error


def run() -> None:
    from jericho.core.services.mailbox import Mailbox
    from telegram.ext import Application

    from nordwaren.telegram.bot import VoiceBot
    from nordwaren.telegram.config import AnswerLogConfig, TransportConfig
    from nordwaren.telegram.relay import Relay
    from nordwaren.telegram.speech import CannedVoices
    from nordwaren.telegram.voice_desk import VoiceDesk

    config = TransportConfig.load()
    stt, tts = speech_providers()
    desk = VoiceDesk(stt, tts, CannedVoices.load(VOICES), config.max_seconds)
    relay = Relay(Mailbox(config.exchange / "inbox"), Mailbox(config.exchange / "outbox"), config.answer_timeout)
    app = Application.builder().token(config.token).build()
    VoiceBot(relay, desk, config.users, journal(AnswerLogConfig.load())).register(app)
    logging.getLogger(__name__).info("Бот запущен: папка обмена %s, пользователей %d", config.exchange, len(config.users))
    app.run_polling()


def journal(config: AnswerLogConfig) -> AnswerLog:
    from nordwaren.telegram.answer_log import NoAnswerLog, SheetsAnswerLog

    if not config.spreadsheet_id:
        return NoAnswerLog()
    logging.getLogger(__name__).info("Журнал ответов: вкладка «%s»", config.sheet)
    return SheetsAnswerLog(log_access().connection(), config.spreadsheet_id, config.sheet)


def log_login() -> None:
    """Вход Google с правом записи (браузер) и вкладка журнала с заголовком. Клиент Google — тот же, что у склада."""
    from nordwaren.telegram.answer_log import LogUnavailable, prepare
    from nordwaren.telegram.config import AnswerLogConfig

    config = AnswerLogConfig.load()
    if not config.spreadsheet_id:
        raise RuntimeError("в telegram.toml нет `[answer_log] spreadsheet_id` — куда писать журнал")
    access = log_access()
    if SHEETS_WRITE not in access.sign_in():
        raise RuntimeError("Google не дал право записи в таблицы: повторите вход и отметьте доступ к таблицам")
    try:
        print(f"Вход для журнала сохранён; {prepare(access.connection(), config.spreadsheet_id, config.sheet)}.")
    except LogUnavailable as error:
        raise RuntimeError(f"Журнал ответов: {error}") from error


def log_access() -> McpAccess:
    from jericho.core import GoogleLogin, McpAccess, McpServer
    from jericho.core.services.adapters.keyring_store import KeyringSecretStore

    server = McpServer(url=SHEETS_MCP, token=LOG_TOKEN, timeout=LOG_TIMEOUT, google=GoogleLogin(scopes=(SHEETS_WRITE,)))
    return McpAccess("sheets-log", server, KeyringSecretStore("nordwaren"))


def record_voices() -> None:
    """Заготовленные голосовые — той же озвучкой, что и ответы: голос один на все исходы."""
    from nordwaren.telegram.speech import Canned

    _, tts = speech_providers()
    VOICES.mkdir(exist_ok=True)
    for canned in Canned:
        (VOICES / f"{canned.value}.ogg").write_bytes(tts.synthesize(canned.text))
        print(f"{canned.value}.ogg — «{canned.text}»")


def speech_providers() -> tuple[GeminiTranscriber, GeminiVoice]:
    from google import genai
    from google.genai import types

    from nordwaren.telegram.config import GEMINI_NAME, SpeechConfig, secret
    from nordwaren.telegram.gemini_speech import GeminiTranscriber, GeminiVoice

    settings = SpeechConfig.load()
    client = genai.Client(api_key=secret(GEMINI_NAME), http_options=types.HttpOptions(api_version="v1beta", retry_options=types.HttpRetryOptions(**RETRY)))
    return GeminiTranscriber(client, settings.stt_model), GeminiVoice(client, settings.tts_model, settings.voice, settings.style)
