"""Склад: каталог товаров из источника и ответ об остатке, который собирает код."""

from nordwaren.skills.nordwaren.application.inventory.catalog import Inventory, InventoryUnavailable, Product
from nordwaren.skills.nordwaren.application.inventory.stock import StockAnswer, StockDesk

__all__ = ["Inventory", "InventoryUnavailable", "Product", "StockAnswer", "StockDesk"]
