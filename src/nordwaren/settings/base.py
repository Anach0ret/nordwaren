"""Настройки ассистента nordwaren: что включено и с какими значениями.

Уровни, от слабого к сильному: умолчания каркаса → этот файл → файлы машины (`~/.config/nordwaren/`).
Вариант выбирает переменная `JERICHO_CONFIGURATION`; без неё — `Live`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from jericho.backends.claude_cli.settings import ClaudeSettings
from jericho.backends.scripted.settings import ScriptedSettings
from jericho.core import AgentSettings, Settings
from jericho.modules.dialogue.settings import DialogueSettings
from jericho.modules.inbox.settings import InboxSettings

from nordwaren.skills.nordwaren.settings import NordwarenSettings


class Base(Settings):
    # Службы — общий доступ навыков к одной внешней системе. Создать: `nordwaren startservice <имя>`.
    INSTALLED_SERVICES: tuple[str, ...] = ()
    # Модули ядра — то, что встаёт в путь поручения. В поставке каркаса: jericho.modules.voice (голос),
    # jericho.modules.dialogue (память разговора), jericho.modules.journal_reader (ручка чтения журнала),
    # jericho.modules.notes (заметки модели; нужен journal_reader), jericho.modules.tasks (задачи без человека:
    # раздел `tasks: TasksSettings`, расписание — поле `schedule` и `nordwaren timers install`),
    # jericho.modules.inbox (поручения сообщениями бота: раздел `inbox: InboxSettings`, docs/inbox.md каркаса).
    # Входящие: голосовые из Telegram приходят запросами в папку обмена; транспорт — отдельный процесс
    # `nordwaren-telegram` (распознавание и озвучка там), ассистент читает папку командой `nordwaren inbox`.
    INSTALLED_MODULES: tuple[str, ...] = ("jericho.modules.inbox", "jericho.modules.dialogue")
    # Слои вокруг поручения — модули из списка выше, у которых есть слой; первый — самый внешний.
    TASK_MIDDLEWARE: tuple[str, ...] = ("jericho.modules.dialogue",)
    # Навыки — действия, которые выбирает модель. Создать: `nordwaren startskill <имя>`.
    INSTALLED_SKILLS: tuple[str, ...] = ("nordwaren.skills.nordwaren",)
    # Руководство навыка — сразу в промпте: на голосовой ответ не тратится лишний ход модели на load_skill.
    PRELOADED_SKILLS: tuple[str, ...] = ("nordwaren",)
    # Общий промпт по порядку. Свой раздел — роль; остальное говорит каркас. Раздел подключённого модуля
    # (`jericho.modules.<имя>:prompt.md`) добавляется сюда же — `nordwaren check` напомнит, если забыть.
    PROMPT_SECTIONS: tuple[str, ...] = (
        "nordwaren.settings:prompt/role.md",
        "jericho.core.prompting:sections/skills.md",
        "jericho.core.prompting:sections/confirmations.md",
        "jericho.core.prompting:sections/edge_cases.md",
        "jericho.modules.inbox:prompt.md",          # поручения из чата; ответ всё равно озвучивается — формат ниже
        "jericho.modules.dialogue:prompt.md",
        # Свой формат вместо sections/format.md: реплика для озвучки до 250 символов, а не строка уведомления до 80.
        "nordwaren.settings:prompt/voice_format.md",
    )
    # Ключи Gemini (эмбеддинги FAQ) и Qdrant Cloud — в связке ключей (`uv run keyring set jericho-nordwaren gemini`, и
    # `qdrant`); в переменные GEMINI_API_KEY и QDRANT_API_KEY их на время запуска кладёт `__main__.py`.
    # Хранилище секретов каркаса — та же связка: из неё штатный вход Google (`nordwaren sheets-login`) читает и продлевает
    # токен склада Sheets (`google_sheets`). Без него склад по MCP всегда отвечает «склад не отвечает».
    secret_store: Literal["none", "keyring"] = "keyring"
    state_name: str = "nordwaren"      # папки состояния: ~/.local/state/nordwaren и $XDG_RUNTIME_DIR/nordwaren
    # Модель — Claude по подписке владельца через программу `claude` (решение владельца 02.12.2026: бесплатно, без
    # лимита ключа). Было: Haiku 4.5 через OpenRouter — недельный лимит школьного ключа исчерпан прогонами.
    agent: AgentSettings = AgentSettings(backend="jericho.backends.claude_cli")
    claude_cli: ClaudeSettings = ClaudeSettings(claude=Path("~/.local/bin/claude"), model="haiku")
    scripted: ScriptedSettings = ScriptedSettings(script="nordwaren.settings:script.yaml")
    # Раздел навыка: FAQ в памяти по умолчанию; адрес кластера Qdrant Cloud — в файле машины, `[nordwaren] faq_qdrant`.
    nordwaren: NordwarenSettings = NordwarenSettings()
    # Последние три пары вопрос/ответ за 10 минут. Inbox выбирает сеанс по Telegram ID.
    dialogue: DialogueSettings = DialogueSettings(minutes=10)
    # Папка обмена — та же, что `exchange` у транспорта. Кому отвечать (Telegram ID) — в файле машины, `[inbox] users`:
    # пусто — не отвечает никому. Модель по подписке — только для её владельца (проверка E016): один пользователь.
    inbox: InboxSettings = InboxSettings(directory=Path("~/.local/share/nordwaren/exchange"))


class Offline(Base):
    """Без модели и сети: бэкенд «сценарий» по `settings/script.yaml` — тесты проекта (`JERICHO_CONFIGURATION=Offline`)."""

    agent: AgentSettings = AgentSettings(backend="jericho.backends.scripted")
    state_name: str = "nordwaren-offline"


class Live(Base):
    """Обычная работа. Адрес кластера Qdrant Cloud — в файле машины (`[nordwaren] faq_qdrant`), загрузка — `nordwaren faq-load`."""


class DryRun(Base):
    """Вхолостую: ручки вызываются, но меняющие команды только записываются в журнал. Своя папка состояния."""

    dry_run: bool = True
    state_name: str = "nordwaren-dry"


class Eval(DryRun):
    """Прогон проверочных фраз (`nordwaren eval`): вхолостую и со своими папками состояния."""

    state_name: str = "nordwaren-eval"
