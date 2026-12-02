"""Навык nordwaren: что он отдаёт ядру и из чего собирается."""

from __future__ import annotations

from collections.abc import Sequence
from importlib.resources import files
from pathlib import Path
from typing import Any

from jericho.core import CoreServices, PromptContext, SkillConfig, SkillSettings, Tool

from nordwaren.skills.nordwaren.adapters.csv_snapshot import CsvInventory
from nordwaren.skills.nordwaren.application.inventory import StockDesk
from nordwaren.skills.nordwaren.context import CatalogContext
from nordwaren.skills.nordwaren.tools.lookup_inventory import LookupInventory

SNAPSHOT = Path(str(files("nordwaren.skills.nordwaren").joinpath("data/inventory_snapshot.csv")))


class NordwarenSkill(SkillConfig[SkillSettings]):
    name = "nordwaren"
    description = "Склад и поддержка Nordwaren: остатки товаров и условия заказа, оплаты, доставки и возврата."

    def ready(self, settings: SkillSettings, core: CoreServices) -> None:
        # Шаг 1 плана: учебный снимок. Google Sheets встанет за тем же портом `Inventory` (шаг 5).
        self._desk = StockDesk(CsvInventory(SNAPSHOT))

    def tools(self) -> Sequence[Tool[Any]]:
        """Ручки навыка — явным списком. Новую создаёт `jericho starttool nordwaren <имя>`, вписать её сюда нужно самому."""
        return (LookupInventory(self._desk),)

    def contexts(self) -> Sequence[PromptContext]:
        return (CatalogContext(self._desk),)
