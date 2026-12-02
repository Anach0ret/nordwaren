"""Точка входа ассистента: называет каркасу свой проект и передаёт ему управление.

Команда `nordwaren` — то же, что `manage.py` у проекта на Django: `nordwaren ask "…"`, `nordwaren check`.
"""

import os

# Переменная окружения → запись связки ключей `jericho-nordwaren`: эмбеддинги FAQ (Gemini) и Qdrant Cloud.
KEYS = {"GEMINI_API_KEY": "gemini", "QDRANT_API_KEY": "qdrant"}


def keys_from_keyring() -> None:
    """Ключи живут в одном месте — связке ключей; на время запуска они кладутся в переменные этого процесса и его
    дочерних (прогон фраз, ответы входящих), на диск не пишутся. Вхолостую каркас навыку секретов не даёт, а FAQ
    читать нужно и в прогоне фраз, поэтому мост здесь. Ключа нет — ручка или бэкенд скажут, какой нужен."""
    import keyring
    from keyring.errors import KeyringError

    for variable, name in KEYS.items():
        if os.environ.get(variable):
            continue
        try:
            key = keyring.get_password("jericho-nordwaren", name)
        except KeyringError:
            return
        if key:
            os.environ[variable] = key


def main() -> None:
    os.environ.setdefault("JERICHO_SETTINGS_MODULE", "nordwaren.settings")
    keys_from_keyring()
    from jericho import main as run

    run()


if __name__ == "__main__":
    main()
