"""Эталоны склада из П14 · 02: число — из источника, ноль — не «нет в каталоге», сбой источника — без числа."""

from collections.abc import Sequence

import pytest
from jericho.core.testing import execute

from nordwaren.skills.nordwaren.adapters.csv_snapshot import CsvInventory
from nordwaren.skills.nordwaren.application.inventory import InventoryUnavailable, Product, StockDesk
from nordwaren.skills.nordwaren.application.inventory.stock import pieces
from nordwaren.skills.nordwaren.context import CatalogContext
from nordwaren.skills.nordwaren.skill import SNAPSHOT
from nordwaren.skills.nordwaren.tools.lookup_inventory import LookupInventory


@pytest.fixture
def tool() -> LookupInventory:
    return LookupInventory(StockDesk(CsvInventory(SNAPSHOT)))


def test_snapshot_matches_the_source_workbook() -> None:
    products = CsvInventory(SNAPSHOT).products()
    assert len(products) == 33
    assert sum(p.quantity for p in products) == 1022          # SUM(D2:D34) учебной таблицы, без строки «Итого»


@pytest.mark.parametrize(("arguments", "stock", "quantity", "say"), [
    ({"asked": "электрочайники", "sku": "BYT-2001"}, "available", 27, "Чайник электрический 1.7л: на складе 27 штук."),
    ({"asked": "настольные лампы", "sku": "ELK-1001"}, "available", 42, "Настольная лампа LED 10W: на складе 42 штуки."),
    ({"asked": "зарядка USB-C", "sku": "ELK-1006"}, "zero", 0, "Зарядное устройство USB-C 65W сейчас нет в наличии: остаток ноль."),
    ({"asked": "чайники", "sku": "BYT-2001", "needed": 30}, "short", 27, "Чайник электрический 1.7л: на складе 27 штук — до 30 штук не хватает 3 штуки."),
    ({"asked": "чайники", "sku": "BYT-2001", "needed": 20}, "available", 27,
     "Чайник электрический 1.7л: на складе 27 штук — 20 штук хватает. Товар не резервирую: остаток может измениться."),
])
def test_reference_answers(tool: LookupInventory, arguments: dict[str, object], stock: str, quantity: int, say: str) -> None:
    result = execute(tool, arguments)
    assert result.ok
    assert (result.data["stock"], result.data["quantity"], result.data["say"]) == (stock, quantity, say)


def test_missing_product_is_not_a_zero_stock(tool: LookupInventory) -> None:
    result = execute(tool, {"asked": "кофемашина"})
    assert result.data["stock"] == "not_in_catalog"
    assert result.data["quantity"] is None
    assert result.data["say"] == "Товара «кофемашина» в нашем каталоге нет."


def test_invented_sku_is_refused(tool: LookupInventory) -> None:
    assert execute(tool, {"asked": "кофемашина", "sku": "BYT-2999"}).error == "unknown_sku"


@pytest.mark.parametrize("arguments", [
    {"asked": "чайник", "sku": "чайник"}, {"asked": "", "sku": "BYT-2001"}, {"asked": "чайник", "needed": 0},
    {"asked": "чайник", "sku": "BYT-2001", "quantity": 500},
])
def test_model_cannot_pass_free_form_or_its_own_numbers(tool: LookupInventory, arguments: dict[str, object]) -> None:
    assert execute(tool, arguments).error == "invalid_parameters"


class DownInventory:
    """Источник, который не отвечает: таблица недоступна, сеть пропала."""

    def products(self) -> Sequence[Product]:
        raise InventoryUnavailable("timeout")


def test_unavailable_source_gives_no_number() -> None:
    desk = StockDesk(DownInventory())
    result = execute(LookupInventory(desk), {"asked": "чайник", "sku": "BYT-2001"})
    assert result.error == "source_unavailable"
    assert "quantity" not in result.data
    assert "недоступен" in CatalogContext(desk).values()["product_catalog"]


def test_catalog_context_lists_every_product_by_sku() -> None:
    lines = CatalogContext(StockDesk(CsvInventory(SNAPSHOT))).values()["product_catalog"].splitlines()
    assert len(lines) == 33
    assert "- BYT-2001 — Чайник электрический 1.7л (Бытовая техника)" in lines


@pytest.mark.parametrize(("count", "spoken"), [
    (1, "1 штука"), (3, "3 штуки"), (5, "5 штук"), (11, "11 штук"), (12, "12 штук"), (21, "21 штука"), (22, "22 штуки"), (111, "111 штук"),
])
def test_pieces_agree_with_number(count: int, spoken: str) -> None:
    assert pieces(count) == spoken
