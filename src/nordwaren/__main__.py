"""Точка входа ассистента: называет каркасу свой проект и передаёт ему управление.

Команда `nordwaren` — то же, что `manage.py` у проекта на Django: `nordwaren ask "…"`, `nordwaren check`.
"""

import os


def main() -> None:
    os.environ.setdefault("JERICHO_SETTINGS_MODULE", "nordwaren.settings")
    from jericho import main as run

    run()


if __name__ == "__main__":
    main()
