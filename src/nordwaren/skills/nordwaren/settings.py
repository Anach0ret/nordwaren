"""Раздел настроек навыка nordwaren: склад (снимок или Google Sheets по MCP) и FAQ — наш стек из Проекта 9 (rag-ingest)."""

from __future__ import annotations

from typing import Literal, Self

from jericho.core import GoogleLogin, McpServer, SkillSettings
from pydantic import Field, model_validator

SHEETS_READ = "https://www.googleapis.com/auth/spreadsheets.readonly"


class NordwarenSettings(SkillSettings):
    inventory_source: Literal["snapshot", "mcp"] = "snapshot"
    inventory_spreadsheet_id: str = Field(default="", pattern=r"^[A-Za-z0-9_-]*$")
    inventory_sheet: str = ""
    inventory_mcp: McpServer = McpServer(
        url="https://sheetsmcp.googleapis.com/mcp/v1self", token="google_sheets",
        google=GoogleLogin(scopes=(SHEETS_READ,)),
    )
    # Адрес кластера Qdrant Cloud — коллекция, загруженная командой `nordwaren faq-load`.
    # ":memory:" — FAQ грузится из faq.json в память процесса при первом вопросе (вхолостую, проверки).
    faq_qdrant: str = ":memory:"
    faq_collection: str = "nordwaren_faq"
    # Эмбеддинги — Gemini, бесплатный уровень Google AI Studio (решение владельца 02.12.2026). Было: OpenRouter
    # `openai/text-embedding-3-small` — недельный лимит школьного ключа исчерпан. Размер 1536, как в П9.
    embedding_model: str = "gemini-embedding-001"
    embedding_dimension: int = 1536
    embedding_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    # Ключи — как у бэкенда модели каркаса: имя переменной окружения, сам ключ — в связке ключей. Переменные заполняет
    # `__main__.py` из связки при запуске. Через `core.secrets` нельзя: вхолостую (прогон фраз) каркас отдаёт пустые
    # секреты, и FAQ в прогоне отвечал бы «база не отвечает» (замер 02.12.2026).
    embedding_key_env: str = "GEMINI_API_KEY"
    qdrant_key_env: str = "QDRANT_API_KEY"

    @model_validator(mode="after")
    def _inventory_target(self) -> Self:
        if self.inventory_source == "mcp" and not (self.inventory_spreadsheet_id and self.inventory_sheet.strip()):
            raise ValueError("Для inventory_source = 'mcp' задайте inventory_spreadsheet_id и inventory_sheet в разделе nordwaren.")
        return self
