# nordwaren

Ассистент на каркасе Jericho. Каркас ставится как пакет; здесь — только то, что относится к этому ассистенту:
настройки и роль, навыки, службы.

- Команда — `nordwaren`: `nordwaren ask "…"`, `nordwaren check`, `nordwaren log`.
- Настройки — `src/nordwaren/settings/base.py`; роль для модели — `src/nordwaren/settings/prompt/role.md`.
- Навыки — `src/nordwaren/skills/`; службы — `src/nordwaren/services/`.
- Как здесь работать агенту — [AGENTS.md](AGENTS.md).

```bash
uv sync
uv run pytest -q
uv run nordwaren check
uv run nordwaren ask "привет"
```
