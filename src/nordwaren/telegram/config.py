"""Настройки транспорта: файл машины `~/.config/nordwaren/telegram.toml` и токен бота в связке ключей.

    exchange = "~/.local/share/nordwaren/exchange"   # та же папка, что `[inbox] directory` у ассистента
    users = [123456789]                              # Telegram ID, кому бот отвечает; те же — в `[inbox] users`

    [speech]                                         # необязательно: поставщик речи — Gemini, ключ `gemini`
    voice = "Charon"

    [answer_log]                                     # необязательно: журнал ответов во вкладке Google Таблицы
    spreadsheet_id = "<id таблицы>"                  # вход с правом записи — `nordwaren-telegram log-login`
    sheet = "Журнал ответов"

Токен бота — `uv run keyring set jericho-nordwaren telegram` (в файлах и журналах его нет).
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_FILE = Path("~/.config/nordwaren/telegram.toml")
DEFAULT_EXCHANGE = Path("~/.local/share/nordwaren/exchange")
KEYRING_SERVICE, TOKEN_NAME, GEMINI_NAME = "jericho-nordwaren", "telegram", "gemini"


def secret(name: str) -> str:
    """Запись связки ключей `jericho-nordwaren`; нет — ошибка с командой, которая её заводит."""
    import keyring

    value = keyring.get_password(KEYRING_SERVICE, name)
    if not value:
        raise RuntimeError(f"нет ключа «{name}»: uv run keyring set {KEYRING_SERVICE} {name}")
    return value


@dataclass(frozen=True, slots=True)
class SpeechConfig:
    """Модели Gemini и голос (проверены 02.12.2026). Стиль озвучки — по умолчанию пустой, как советует документация."""

    stt_model: str = "gemini-3.5-flash-lite"
    tts_model: str = "gemini-3.8-flash-lite-tts"
    voice: str = "Charon"
    style: str = ""

    @classmethod
    def load(cls, path: Path = DEFAULT_FILE) -> SpeechConfig:
        file = path.expanduser()
        data = tomllib.loads(file.read_text(encoding="utf-8")).get("speech", {}) if file.is_file() else {}
        return cls(**{name: str(value) for name, value in data.items() if name in cls.__dataclass_fields__})


@dataclass(frozen=True, slots=True)
class AnswerLogConfig:
    """Куда писать журнал ответов. Нет раздела `[answer_log]` — журнал выключен."""

    spreadsheet_id: str = ""
    sheet: str = "Журнал ответов"

    @classmethod
    def load(cls, path: Path = DEFAULT_FILE) -> AnswerLogConfig:
        file = path.expanduser()
        data = tomllib.loads(file.read_text(encoding="utf-8")).get("answer_log", {}) if file.is_file() else {}
        config = cls(**{name: str(value) for name, value in data.items() if name in cls.__dataclass_fields__})
        if config.spreadsheet_id and not re.fullmatch(r"[A-Za-z0-9_-]+", config.spreadsheet_id):
            raise RuntimeError(f"{file}: `answer_log.spreadsheet_id` — идентификатор из ссылки на таблицу")
        if config.spreadsheet_id and not config.sheet.strip():
            raise RuntimeError(f"{file}: `answer_log.sheet` — имя вкладки журнала")
        return config


@dataclass(frozen=True, slots=True)
class TransportConfig:
    token: str
    users: frozenset[int]
    exchange: Path = DEFAULT_EXCHANGE.expanduser()
    answer_timeout: float = 120.0     # секунд ждать ассистента, потом «ответ задерживается»
    max_seconds: int = 60             # голосовое длиннее — «задайте один короткий вопрос», без распознавания

    @classmethod
    def load(cls, path: Path = DEFAULT_FILE) -> TransportConfig:
        file = path.expanduser()
        if not file.is_file():
            raise RuntimeError(f"нет {file}: заведи его с `users = [<твой Telegram ID>]` (образец — config/telegram.example.toml)")
        data = tomllib.loads(file.read_text(encoding="utf-8"))
        users = data.get("users")
        if not isinstance(users, list) or not users or not all(isinstance(user, int) for user in users):
            raise RuntimeError(f"{file}: `users` — непустой список Telegram ID числами")
        return cls(
            token=secret(TOKEN_NAME),
            users=frozenset(users),
            exchange=Path(str(data.get("exchange", DEFAULT_EXCHANGE))).expanduser(),
            answer_timeout=float(data.get("answer_timeout", 120.0)),
            max_seconds=int(data.get("max_seconds", 60)),
        )
