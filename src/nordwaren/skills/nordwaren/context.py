"""Список товаров для модели — из того же источника, что и остатки: модель выбирает артикул, но не число."""

from __future__ import annotations

from jericho.core import ToolRefusal

from nordwaren.skills.nordwaren.application.inventory import StockDesk


class CatalogContext:
    def __init__(self, desk: StockDesk) -> None:
        self._desk = desk

    def values(self) -> dict[str, str]:
        try:
            products = self._desk.catalog()
        except ToolRefusal:
            return {"product_catalog": "Список товаров недоступен: склад не отвечает. Остатки не называй, артикул не угадывай."}
        return {"product_catalog": "\n".join(f"- {p.sku} — {p.name} ({p.category})" for p in products)}
