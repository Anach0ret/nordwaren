"""Контракт Sheets MCP: только закреплённый источник, актуальные остатки и отказ без подстановки снимка."""

import argparse
import csv
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest
from jericho.core import ForeignText, McpAccess, McpOutcomeUnknown, McpRemoteTool, McpReply, McpUnavailable, MemorySecretStore
from jericho.core.testing import execute, fake_core
from pydantic import ValidationError

from nordwaren.skills.nordwaren.adapters.mcp_inventory import HEADERS, McpInventory
from nordwaren.skills.nordwaren.application.inventory import InventoryUnavailable, StockDesk
from nordwaren.skills.nordwaren.commands.sheets_login import SheetsLogin
from nordwaren.skills.nordwaren.context import CatalogContext
from nordwaren.skills.nordwaren.settings import SHEETS_READ, NordwarenSettings
from nordwaren.skills.nordwaren.skill import SNAPSHOT, NordwarenSkill
from nordwaren.skills.nordwaren.tools.lookup_inventory import LookupInventory


class Sheets:
    def __init__(self, rows: list[list[object]]) -> None:
        self.reply = McpReply(False, json.dumps({"values": rows}, ensure_ascii=False))
        self.error: Exception | None = None
        self.calls: list[tuple[str, dict[str, object]]] = []

    def tools(self) -> Sequence[McpRemoteTool]:
        raise AssertionError("Адаптер не должен открывать произвольные инструменты модели")

    def call(self, tool: str, arguments: Mapping[str, object]) -> McpReply:
        self.calls.append((tool, dict(arguments)))
        if self.error:
            raise self.error
        return self.reply


@pytest.fixture
def rows() -> list[list[object]]:
    with SNAPSHOT.open(encoding="utf-8", newline="") as stream:
        return [list(HEADERS), *[list(row.values()) for row in csv.DictReader(stream)]]


def inventory(sheets: Sheets, foreign: ForeignText | None = None) -> McpInventory:
    return McpInventory(sheets, "fixed-spreadsheet", "Склад 'Nordwaren'", foreign or ForeignText())


def test_source_is_fixed_and_every_read_fetches_new_values(rows: list[list[object]]) -> None:
    sheets, foreign = Sheets(rows), ForeignText()
    source = inventory(sheets, foreign)
    assert len(source.products()) == 33
    assert sum(product.quantity for product in source.products()) == 1022
    rows[1][3] = 4
    sheets.reply = McpReply(False, json.dumps({"values": rows}))
    assert source.products()[0].quantity == 4
    assert sheets.calls == [("get_values", {
        "spreadsheetId": "fixed-spreadsheet", "range": "'Склад ''Nordwaren'''!A1:G34",
    })] * 3
    assert foreign.sources == frozenset({"sheetsmcp.googleapis.com"})


@pytest.mark.parametrize(("sku", "quantity", "stock"), [
    ("BYT-2001", 27, "available"), ("ELK-1001", 42, "available"), ("ELK-1006", 0, "zero"),
])
def test_reference_answers_use_mcp_data(rows: list[list[object]], sku: str, quantity: int, stock: str) -> None:
    result = execute(LookupInventory(StockDesk(inventory(Sheets(rows)))), {"asked": "товар", "sku": sku})
    assert result.ok
    assert result.data["quantity"] == quantity
    assert result.data["stock"] == stock


@pytest.mark.parametrize("price", ["18,90", "18,90 EUR", 18.9])
def test_numeric_cells_and_decimal_comma_are_supported(rows: list[list[object]], price: object) -> None:
    rows[1][3], rows[1][4] = 42.0, price
    product = inventory(Sheets(rows)).products()[0]
    assert (product.quantity, product.price_eur) == (42, "18.90")


@pytest.mark.parametrize(("column", "value"), [
    (0, "Итого"), (0, "ELK-1002"), (1, ""), (2, None), (3, -1), (3, 1.5), (3, True),
    (3, "NaN"), (3, "1 000"), (3, "1,000"), (3, "42 EUR"), (4, "Infinity"), (4, "18,90 USD"), (4, "18.901"),
    (5, ""), (6, "не дата"),
])
def test_bad_row_invalidates_the_source(rows: list[list[object]], column: int, value: object) -> None:
    rows[1][column] = value
    with pytest.raises(InventoryUnavailable):
        inventory(Sheets(rows)).products()


@pytest.mark.parametrize("text", [
    "not json", "null", "[]", "{}", '{"values": []}', '{"values": {}}',
    '{"values": [null]}', '{"error": {"message": "MissingRequiredClientCapability"}}',
])
def test_malformed_reply_is_not_an_empty_catalog(rows: list[list[object]], text: str) -> None:
    sheets = Sheets(rows)
    sheets.reply = McpReply(False, text)
    with pytest.raises(InventoryUnavailable):
        inventory(sheets).products()


@pytest.mark.parametrize("change", ["header", "missing", "extra", "width"])
def test_table_shape_is_checked(rows: list[list[object]], change: str) -> None:
    if change == "header":
        rows[0][3], rows[0][4] = rows[0][4], rows[0][3]
    elif change == "missing":
        rows.pop()
    elif change == "extra":
        rows.append(["Итого", "", "", 1022])
    else:
        rows[1].pop()
    with pytest.raises(InventoryUnavailable):
        inventory(Sheets(rows)).products()


@pytest.mark.parametrize("failure", ["unavailable", "timeout", "elicitation"])
def test_source_failure_becomes_refusal_without_quantity(rows: list[list[object]], failure: str) -> None:
    sheets = Sheets(rows)
    if failure == "unavailable":
        sheets.error = McpUnavailable("401")
    elif failure == "timeout":
        sheets.error = McpOutcomeUnknown("timeout")
    else:
        sheets.reply = McpReply(True, "MissingRequiredClientCapability")
    desk = StockDesk(inventory(sheets))
    result = execute(LookupInventory(desk), {"asked": "лампа", "sku": "ELK-1001"})
    assert not result.ok
    assert result.error == "source_unavailable"
    assert "quantity" not in result.data
    assert "Список товаров недоступен" in CatalogContext(desk).values()["product_catalog"]


def test_skill_assembles_the_mcp_source_without_exposing_google_tools(
    rows: list[list[object]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sheets = Sheets(rows)
    monkeypatch.setattr(McpAccess, "connection", lambda self: sheets)
    settings = NordwarenSettings(inventory_source="mcp", inventory_spreadsheet_id="fixed-spreadsheet", inventory_sheet="Склад")
    core, skill = fake_core(tmp_path), NordwarenSkill()
    skill.ready(settings, core)
    tools = skill.tools()
    assert {tool.name for tool in tools} == {"lookup_inventory", "search_faq"}
    lookup = next(tool for tool in tools if tool.name == "lookup_inventory")
    assert execute(lookup, {"asked": "лампа", "sku": "ELK-1001"}).data["quantity"] == 42
    assert sheets.calls == [("get_values", {"spreadsheetId": "fixed-spreadsheet", "range": "'Склад'!A1:G34"})]
    assert core.foreign.sources == {"sheetsmcp.googleapis.com"}
    assert "sheets-login" in {command.name for command in skill.commands()}


def test_mcp_dry_run_never_falls_back_to_the_snapshot(tmp_path: Path) -> None:
    settings = NordwarenSettings(inventory_source="mcp", inventory_spreadsheet_id="fixed-spreadsheet", inventory_sheet="Склад")
    skill = NordwarenSkill()
    skill.ready(settings, fake_core(tmp_path))  # dry_run, без ключей и сети
    lookup = next(tool for tool in skill.tools() if tool.name == "lookup_inventory")
    result = execute(lookup, {"asked": "лампа", "sku": "ELK-1001"})
    assert result.error == "source_unavailable" and "quantity" not in result.data


def test_source_selection_requires_a_target_and_rejects_unknown_sources() -> None:
    with pytest.raises(ValidationError, match="inventory_spreadsheet_id"):
        NordwarenSettings(inventory_source="mcp")
    with pytest.raises(ValidationError):
        NordwarenSettings(inventory_source="other")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        NordwarenSettings(inventory_spreadsheet_id="https://sheets.example/table")


def test_login_is_explicit_and_does_not_claim_the_table_is_connected(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[str | None] = []

    def sign_in(self: McpAccess, client_file: str | None = None) -> tuple[str, ...]:
        calls.append(client_file)
        return (SHEETS_READ,)

    monkeypatch.setattr(McpAccess, "sign_in", sign_in)
    command = SheetsLogin(McpAccess("sheets", NordwarenSettings().inventory_mcp, MemorySecretStore()))
    parser = argparse.ArgumentParser()
    command.configure(parser)
    command.run(parser.parse_args(["--client-file", "client.json"]))
    assert calls == ["client.json"]
    assert "Таблица ещё не проверена" in capsys.readouterr().out


def test_login_reports_missing_read_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(McpAccess, "sign_in", lambda self, client_file: ())
    command = SheetsLogin(McpAccess("sheets", NordwarenSettings().inventory_mcp, MemorySecretStore()))
    with pytest.raises(SystemExit, match="не дал право чтения"):
        command.run(argparse.Namespace(client_file=None))


def test_dry_run_login_refuses_before_reading_any_client_file() -> None:
    access = McpAccess("sheets", NordwarenSettings().inventory_mcp, MemorySecretStore(), dry_run=True)
    with pytest.raises(SystemExit, match="вхолостую"):
        SheetsLogin(access).run(argparse.Namespace(client_file="does-not-exist.json"))
