"""Настройки ассистента nordwaren: что включено и с какими значениями.

Уровни, от слабого к сильному: умолчания каркаса → этот файл → файлы машины (`~/.config/nordwaren/`).
Вариант выбирает переменная `JERICHO_CONFIGURATION`; без неё — `Live`.
"""

from __future__ import annotations

from typing import Literal

from jericho.backends.scripted.settings import ScriptedSettings
from jericho.core import AgentSettings, Settings

from nordwaren.skills.nordwaren.settings import NordwarenSettings


class Base(Settings):
    # Службы — общий доступ навыков к одной внешней системе. Создать: `nordwaren startservice <имя>`.
    INSTALLED_SERVICES: tuple[str, ...] = ()
    # Модули ядра — то, что встаёт в путь поручения. В поставке каркаса: jericho.modules.voice (голос),
    # jericho.modules.dialogue (память разговора), jericho.modules.journal_reader (ручка чтения журнала),
    # jericho.modules.notes (заметки модели; нужен journal_reader), jericho.modules.tasks (задачи без человека:
    # раздел `tasks: TasksSettings`, расписание — поле `schedule` и `nordwaren timers install`),
    # jericho.modules.inbox (поручения сообщениями бота: раздел `inbox: InboxSettings`, docs/inbox.md каркаса).
    INSTALLED_MODULES: tuple[str, ...] = ()
    # Слои вокруг поручения — модули из списка выше, у которых есть слой; первый — самый внешний.
    TASK_MIDDLEWARE: tuple[str, ...] = ()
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
        # Свой формат вместо sections/format.md: реплика для озвучки до 250 символов, а не строка уведомления до 80.
        "nordwaren.settings:prompt/voice_format.md",
    )
    # Ключи OpenRouter и Qdrant Cloud — в связке ключей: `uv run keyring set jericho-nordwaren openrouter` (и `qdrant`).
    secret_store: Literal["none", "keyring"] = "keyring"
    state_name: str = "nordwaren"      # папки состояния: ~/.local/state/nordwaren и $XDG_RUNTIME_DIR/nordwaren
    # Бэкенд «сценарий» отвечает по файлу и не требует ключа — с него начинают. Настоящая модель — одна из трёх
    # (подробно в docs/backends.md каркаса):
    #   jericho.backends.claude_cli     программа `claude` по подписке; раздел `claude_cli: ClaudeSettings`
    #   jericho.backends.anthropic_api  ключ Anthropic в переменной ANTHROPIC_API_KEY; раздел `anthropic_api: AnthropicSettings`
    #   jericho.backends.openai_api     любой адрес с протоколом OpenAI: OpenRouter, Ollama; раздел `openai_api: OpenAiSettings`
    agent: AgentSettings = AgentSettings(backend="jericho.backends.scripted")
    scripted: ScriptedSettings = ScriptedSettings(script="nordwaren.settings:script.yaml")
    # Раздел навыка: FAQ в памяти по умолчанию; адрес кластера Qdrant Cloud — в файле машины, `[nordwaren] faq_qdrant`.
    nordwaren: NordwarenSettings = NordwarenSettings()


class Live(Base):
    """Обычная работа. Адрес кластера Qdrant Cloud — в файле машины (`[nordwaren] faq_qdrant`), загрузка — `nordwaren faq-load`."""


class DryRun(Base):
    """Вхолостую: ручки вызываются, но меняющие команды только записываются в журнал. Своя папка состояния."""

    dry_run: bool = True
    state_name: str = "nordwaren-dry"


class Eval(DryRun):
    """Прогон проверочных фраз (`nordwaren eval`): вхолостую и со своими папками состояния."""

    state_name: str = "nordwaren-eval"
