"""Порт склада. Источник — Google Sheets вживую или учебный снимок; навык знает только этот протокол."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Product:
    sku: str
    name: str
    category: str
    quantity: int
    price_eur: str


class InventoryUnavailable(Exception):
    """Источник остатков не ответил или ответил не таблицей товаров."""


class Inventory(Protocol):
    def products(self) -> Sequence[Product]:
        """Все товарные строки — каждый раз из источника: остаток не кешируется. Сбой — `InventoryUnavailable`."""
        ...
