"""Чтение учебного склада через Sheets MCP. Соединение с авторизацией передаёт точка сборки.

Включается настройкой inventory_source = "mcp" через открытый API Google OAuth Jericho 0.79.
Таблица и вкладка задаются при сборке, модель не выбирает источник или инструмент MCP.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal, InvalidOperation

from jericho.core import ForeignText, McpConnection, McpOutcomeUnknown, McpUnavailable

from nordwaren.skills.nordwaren.application.inventory import InventoryUnavailable, Product

SOURCE = "sheetsmcp.googleapis.com"       # чей текст модель читает, когда видит строки склада
HEADERS = (
    "Артикул", "Наименование товара", "Категория", "Остаток (шт)",
    "Цена за единицу (EUR)", "Склад / секция", "Дата последнего поступления",
)


class McpInventory:
    def __init__(self, connection: McpConnection, spreadsheet_id: str, sheet: str, foreign: ForeignText) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", spreadsheet_id) or not sheet.strip():
            raise ValueError("Укажите spreadsheet_id и имя вкладки склада в настройках проекта.")
        self._connection = connection
        self._spreadsheet_id = spreadsheet_id
        self._range = "'" + sheet.replace("'", "''") + "'!A1:G34"
        self._foreign = foreign

    def products(self) -> Sequence[Product]:
        try:
            reply = self._connection.call("get_values", {"spreadsheetId": self._spreadsheet_id, "range": self._range})
        except (McpUnavailable, McpOutcomeUnknown) as error:
            raise InventoryUnavailable("Sheets MCP не ответил: проверьте доступ Google и повторите чтение.") from error
        if reply.is_error:
            # Не передаём сырой текст ошибки Google модели или журналу: там могут быть чужие данные.
            raise InventoryUnavailable("Sheets MCP отказал в чтении: проверьте вход, права и поддержку согласования Google.")
        try:
            products = _products(json.loads(reply.text))
        except (ValueError, InvalidOperation) as error:
            raise InventoryUnavailable("Sheets MCP вернул не учебный склад: проверьте вкладку, заголовки и 33 товарные строки.") from error
        self._foreign.read_from(SOURCE)
        return products


def _products(payload: object) -> tuple[Product, ...]:
    if not isinstance(payload, dict) or payload.get("error"):
        raise ValueError("ожидался ответ get_values")
    rows = payload.get("values")
    if not isinstance(rows, list) or len(rows) != 34 or rows[0] != list(HEADERS):
        raise ValueError("ожидались заголовки и 33 товара")
    products = tuple(_product(row) for row in rows[1:])
    if len({product.sku for product in products}) != len(products):
        raise ValueError("артикулы должны быть уникальны")
    return products


def _product(row: object) -> Product:
    if not isinstance(row, list) or len(row) != 7:
        raise ValueError("ожидались семь колонок")
    sku, name, category, raw_quantity, raw_price, section, receipt = row
    sku, name, category = _text(sku), _text(name), _text(category)
    if not re.fullmatch(r"[A-Z]{3}-[0-9]{4}", sku):
        raise ValueError("неверный артикул")
    quantity, price = _number(raw_quantity), _price(raw_price)
    if quantity != quantity.to_integral_value() or price != price.quantize(Decimal("0.01")):
        raise ValueError("остаток должен быть целым, цена — с точностью до цента")
    _text(section)
    date.fromisoformat(_text(receipt))
    return Product(sku, name, category, int(quantity), format(price, ".2f"))


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("ожидалась непустая строка")
    return value.strip()


def _number(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        raise ValueError("ожидалось число")
    text = str(value).strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", text):
        raise ValueError("ожидалось неотрицательное число без валюты и разделителей тысяч")
    return Decimal(text)


def _price(value: object) -> Decimal:
    # Sheets MCP отдаёт отображаемое значение: в ru_RU цена учебного файла — «18,90 EUR».
    if isinstance(value, str):
        value = value.strip().removesuffix(" EUR")
    return _number(value)
