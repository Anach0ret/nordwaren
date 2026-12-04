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

## Голосовой бот Telegram

Два процесса и общая папка обмена (`~/.local/share/nordwaren/exchange`):

```bash
uv run keyring set jericho-nordwaren telegram    # токен бота; gemini и qdrant — уже там
cp config/telegram.example.toml ~/.config/nordwaren/telegram.toml && chmod 600 ~/.config/nordwaren/telegram.toml
# в ~/.config/nordwaren/local.toml:  [inbox] users = { "<твой Telegram ID>" = "владелец" }
uv run nordwaren inbox                # ассистент: берёт вопросы из папки, кладёт ответы
uv run nordwaren-telegram             # бот: голосовое → Gemini → папка; ответ → Gemini → голосовое
uv run nordwaren-telegram voices      # перезаписать заготовленные голосовые (тишина, не голос, сбои)
```

