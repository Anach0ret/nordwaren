"""Навык nordwaren: что он отдаёт ядру и из чего собирается."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jericho.core import Command, CoreServices, McpAccess, PromptContext, SkillConfig, Tool

from nordwaren.skills.nordwaren.adapters.csv_snapshot import CsvInventory
from nordwaren.skills.nordwaren.adapters.mcp_inventory import SOURCE, McpInventory
from nordwaren.skills.nordwaren.adapters.stored_catalog import StoredCatalog
from nordwaren.skills.nordwaren.application.faq import FaqDesk, FaqHit, FaqIndex, load_entries
from nordwaren.skills.nordwaren.application.inventory import Inventory, StockDesk
from nordwaren.skills.nordwaren.commands.faq_load import FaqLoad
from nordwaren.skills.nordwaren.commands.sheets_login import SheetsLogin
from nordwaren.skills.nordwaren.context import CatalogContext
from nordwaren.skills.nordwaren.settings import NordwarenSettings
from nordwaren.skills.nordwaren.tools.lookup_inventory import LookupInventory
from nordwaren.skills.nordwaren.tools.search_faq import SearchFaq

if TYPE_CHECKING:
    from nordwaren.skills.nordwaren.adapters.qdrant_faq import QdrantFaq

DATA = files("nordwaren.skills.nordwaren").joinpath("data")
SNAPSHOT = Path(str(DATA.joinpath("inventory_snapshot.csv")))
FAQ_DATA = Path(str(DATA.joinpath("faq.json")))
CATALOG_FRESH = 300.0      # секунд: каталог Sheets для промпта берётся из файла; остаток — всегда из таблицы


class NordwarenSkill(SkillConfig[NordwarenSettings]):
    name = "nordwaren"
    description = "Склад и поддержка Nordwaren: остатки товаров и условия заказа, оплаты, доставки и возврата."
    settings_class = NordwarenSettings

    def ready(self, settings: NordwarenSettings, core: CoreServices) -> None:
        # Склад — таблица магазина, а не того, кто спрашивает: один вход магазина (`sheets-login`), без `user=core.user`.
        # Иначе каркас ищет токен `google_sheets:<Telegram ID>`, и из чата склад всегда «не отвечает» (замер 03.12.2026).
        self._sheets = McpAccess("sheets", settings.inventory_mcp, core.secrets, dry_run=core.dry_run)
        inventory = self._inventory(settings, core)
        self._stock = StockDesk(inventory)
        self._catalog = self._stock if settings.inventory_source == "snapshot" else StockDesk(
            StoredCatalog(inventory, core.paths.state_dir / "catalog.json", CATALOG_FRESH, core.foreign, SOURCE)
        )
        self._settings = settings
        self._qdrant: QdrantFaq | None = None
        # FAQ собирается при первом поиске: клиенты Qdrant и OpenAI грузятся ~1,1 с, а нужны не каждому вопросу —
        # каждый вопрос стартует два процесса (ответ и сервер ручек), замер 03.12.2026.
        self._faq = FaqDesk(DeferredFaq(self._faq_index))

    def tools(self) -> Sequence[Tool[Any]]:
        """Ручки навыка — явным списком. Новую создаёт `jericho starttool nordwaren <имя>`, вписать её сюда нужно самому."""
        return (LookupInventory(self._stock), SearchFaq(self._faq))

    def contexts(self) -> Sequence[PromptContext]:
        return (CatalogContext(self._catalog),)

    def commands(self) -> Sequence[Command]:
        return (FaqLoad(self._qdrant_faq, FAQ_DATA, self._settings.faq_qdrant), SheetsLogin(self._sheets))

    def _inventory(self, settings: NordwarenSettings, core: CoreServices) -> Inventory:
        if settings.inventory_source == "snapshot":
            return CsvInventory(SNAPSHOT)
        return McpInventory(self._sheets.connection(), settings.inventory_spreadsheet_id, settings.inventory_sheet, core.foreign)

    def _faq_index(self) -> FaqIndex:
        if self._settings.faq_qdrant != ":memory:":
            return self._qdrant_faq()
        from nordwaren.skills.nordwaren.adapters.qdrant_faq import PreloadedFaq

        sha, entries = load_entries(FAQ_DATA)
        return PreloadedFaq(self._qdrant_faq(), entries, sha)

    def _qdrant_faq(self) -> QdrantFaq:
        if self._qdrant is None:
            from qdrant_client import QdrantClient

            from nordwaren.skills.nordwaren.adapters.openai_embeddings import OpenAiEmbedder
            from nordwaren.skills.nordwaren.adapters.qdrant_faq import QdrantFaq

            settings = self._settings
            embedder = OpenAiEmbedder(
                lambda: os.environ.get(settings.embedding_key_env), settings.embedding_model, settings.embedding_dimension,
                settings.embedding_base_url, f"нет ключа эмбеддингов в {settings.embedding_key_env}: uv run keyring set jericho-nordwaren gemini",
            )
            in_memory = settings.faq_qdrant == ":memory:"
            client = QdrantClient(location=settings.faq_qdrant, api_key=None if in_memory else os.environ.get(settings.qdrant_key_env))
            self._qdrant = QdrantFaq(client, settings.faq_collection, embedder)
        return self._qdrant


class DeferredFaq:
    """Индекс FAQ, который собирается при первом поиске и дальше переиспользуется."""

    def __init__(self, build: Callable[[], FaqIndex]) -> None:
        self._build = build
        self._index: FaqIndex | None = None

    def search(self, question: str, limit: int) -> Sequence[FaqHit]:
        if self._index is None:
            self._index = self._build()
        return self._index.search(question, limit)
