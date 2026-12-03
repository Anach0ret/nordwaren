"""Навык nordwaren: что он отдаёт ядру и из чего собирается."""

from __future__ import annotations

import os
from collections.abc import Sequence
from importlib.resources import files
from pathlib import Path
from typing import Any

from jericho.core import Command, CoreServices, McpAccess, PromptContext, SkillConfig, Tool
from qdrant_client import QdrantClient

from nordwaren.skills.nordwaren.adapters.csv_snapshot import CsvInventory
from nordwaren.skills.nordwaren.adapters.mcp_inventory import McpInventory
from nordwaren.skills.nordwaren.adapters.openai_embeddings import OpenAiEmbedder
from nordwaren.skills.nordwaren.adapters.qdrant_faq import PreloadedFaq, QdrantFaq
from nordwaren.skills.nordwaren.application.faq import FaqDesk, FaqIndex, load_entries
from nordwaren.skills.nordwaren.application.inventory import Inventory, StockDesk
from nordwaren.skills.nordwaren.commands.faq_load import FaqLoad
from nordwaren.skills.nordwaren.commands.sheets_login import SheetsLogin
from nordwaren.skills.nordwaren.context import CatalogContext
from nordwaren.skills.nordwaren.settings import NordwarenSettings
from nordwaren.skills.nordwaren.tools.lookup_inventory import LookupInventory
from nordwaren.skills.nordwaren.tools.search_faq import SearchFaq

DATA = files("nordwaren.skills.nordwaren").joinpath("data")
SNAPSHOT = Path(str(DATA.joinpath("inventory_snapshot.csv")))
FAQ_DATA = Path(str(DATA.joinpath("faq.json")))


class NordwarenSkill(SkillConfig[NordwarenSettings]):
    name = "nordwaren"
    description = "Склад и поддержка Nordwaren: остатки товаров и условия заказа, оплаты, доставки и возврата."
    settings_class = NordwarenSettings

    def ready(self, settings: NordwarenSettings, core: CoreServices) -> None:
        # Склад — таблица магазина, а не того, кто спрашивает: один вход магазина (`sheets-login`), без `user=core.user`.
        # Иначе каркас ищет токен `google_sheets:<Telegram ID>`, и из чата склад всегда «не отвечает» (замер 03.12.2026).
        self._sheets = McpAccess("sheets", settings.inventory_mcp, core.secrets, dry_run=core.dry_run)
        self._stock = StockDesk(self._inventory(settings, core))
        embedder = OpenAiEmbedder(
            lambda: os.environ.get(settings.embedding_key_env), settings.embedding_model, settings.embedding_dimension,
            settings.embedding_base_url, f"нет ключа эмбеддингов в {settings.embedding_key_env}: uv run keyring set jericho-nordwaren gemini",
        )
        in_memory = settings.faq_qdrant == ":memory:"
        client = QdrantClient(location=settings.faq_qdrant, api_key=None if in_memory else os.environ.get(settings.qdrant_key_env))
        self._qdrant = QdrantFaq(client, settings.faq_collection, embedder)
        self._target = settings.faq_qdrant
        self._faq = FaqDesk(self._faq_index())

    def tools(self) -> Sequence[Tool[Any]]:
        """Ручки навыка — явным списком. Новую создаёт `jericho starttool nordwaren <имя>`, вписать её сюда нужно самому."""
        return (LookupInventory(self._stock), SearchFaq(self._faq))

    def contexts(self) -> Sequence[PromptContext]:
        return (CatalogContext(self._stock),)

    def commands(self) -> Sequence[Command]:
        return (FaqLoad(self._qdrant, FAQ_DATA, self._target), SheetsLogin(self._sheets))

    def _inventory(self, settings: NordwarenSettings, core: CoreServices) -> Inventory:
        if settings.inventory_source == "snapshot":
            return CsvInventory(SNAPSHOT)
        return McpInventory(self._sheets.connection(), settings.inventory_spreadsheet_id, settings.inventory_sheet, core.foreign)

    def _faq_index(self) -> FaqIndex:
        if self._target != ":memory:":
            return self._qdrant
        sha, entries = load_entries(FAQ_DATA)
        return PreloadedFaq(self._qdrant, entries, sha)
