"""Учебный снимок склада (CSV из Nordwaren_sklad_ostatki.xlsx): тесты, «вхолостую» и работа без сети."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path

from nordwaren.skills.nordwaren.application.inventory import InventoryUnavailable, Product


class CsvInventory:
    def __init__(self, path: Path) -> None:
        self._path = path

    def products(self) -> Sequence[Product]:
        try:
            with self._path.open(encoding="utf-8", newline="") as stream:
                return tuple(
                    Product(row["sku"], row["name"], row["category"], int(row["quantity"]), row["price_eur"])
                    for row in csv.DictReader(stream)
                )
        except (OSError, KeyError, ValueError) as error:
            raise InventoryUnavailable(f"{self._path}: {error}") from error
