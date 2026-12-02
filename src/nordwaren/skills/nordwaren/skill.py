"""Навык nordwaren: что он отдаёт ядру и из чего собирается."""

from __future__ import annotations

import os
from collections.abc import Sequence
from importlib.resources import files
from pathlib import Path
from typing import Any

from jericho.core import Command, CoreServices, PromptContext, SkillConfig, Tool
from qdrant_client import QdrantClient

from nordwaren.skills.nordwaren.adapters.csv_snapshot import CsvInventory
from nordwaren.skills.nordwaren.adapters.openai_embeddings import OpenAiEmbedder
from nordwaren.skills.nordwaren.adapters.qdrant_faq import PreloadedFaq, QdrantFaq
from nordwaren.skills.nordwaren.application.faq import FaqDesk, FaqIndex, load_entries
from nordwaren.skills.nordwaren.application.inventory import StockDesk
from nordwaren.skills.nordwaren.commands.faq_load import FaqLoad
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
        # Склад — учебный снимок; Google Sheets встанет за тем же портом `Inventory` (шаг 5 плана).
        self._stock = StockDesk(CsvInventory(SNAPSHOT))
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
        return (FaqLoad(self._qdrant, FAQ_DATA, self._target),)

    def _faq_index(self) -> FaqIndex:
        if self._target != ":memory:":
            return self._qdrant
        sha, entries = load_entries(FAQ_DATA)
        return PreloadedFaq(self._qdrant, entries, sha)
