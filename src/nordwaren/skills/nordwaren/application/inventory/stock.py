"""Ответ об остатке. Модель выбирает артикул из каталога, а есть ли он и сколько штук — читает код из источника."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from jericho.core import ToolRefusal

from nordwaren.skills.nordwaren.application.inventory.catalog import Inventory, InventoryUnavailable, Product

log = logging.getLogger(__name__)


class Stock(StrEnum):
    AVAILABLE = "available"      # есть, сколько-то штук
    SHORT = "short"              # есть, но меньше, чем нужно клиенту
    ZERO = "zero"                # товар в каталоге, остаток 0 — не «нет в каталоге»
    NOT_IN_CATALOG = "not_in_catalog"


@dataclass(frozen=True, slots=True)
class StockAnswer:
    stock: Stock
    say: str                     # фраза клиенту: число из строки источника
    product: Product | None = None


class StockDesk:
    def __init__(self, inventory: Inventory) -> None:
        self._inventory = inventory

    def catalog(self) -> Sequence[Product]:
        try:
            return self._inventory.products()
        except InventoryUnavailable as error:
            log.warning("склад недоступен: %s", error)
            raise ToolRefusal("source_unavailable", подсказка="Склад сейчас не отвечает: извинись и попроси повторить вопрос позже. Остаток не называй.") from error

    def answer(self, asked: str, sku: str | None, needed: int | None) -> StockAnswer:
        if sku is None:
            return StockAnswer(Stock.NOT_IN_CATALOG, f"Товара «{asked}» в нашем каталоге нет.")
        product = self._product(sku)
        if product.quantity == 0:
            return StockAnswer(Stock.ZERO, f"{product.name} сейчас нет в наличии: остаток ноль.", product)
        on_hand = f"{product.name}: на складе {pieces(product.quantity)}"
        if needed is None:
            return StockAnswer(Stock.AVAILABLE, f"{on_hand}.", product)
        if needed > product.quantity:
            return StockAnswer(Stock.SHORT, f"{on_hand} — до {pieces(needed)} не хватает {pieces(needed - product.quantity)}.", product)
        return StockAnswer(Stock.AVAILABLE, f"{on_hand} — {pieces(needed)} хватает. Товар не резервирую: остаток может измениться.", product)

    def _product(self, sku: str) -> Product:
        for product in self.catalog():
            if product.sku == sku:
                return product
        raise ToolRefusal("unknown_sku", подсказка="Такого артикула нет в каталоге. Возьми артикул из списка товаров или вызови без sku, если товара в списке нет.")


def pieces(count: int) -> str:
    """«1 штука», «3 штуки», «27 штук»: число произносит синтез речи, форму слова выбирает код."""
    if count % 10 == 1 and count % 100 != 11:
        word = "штука"
    elif count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        word = "штуки"
    else:
        word = "штук"
    return f"{count} {word}"
