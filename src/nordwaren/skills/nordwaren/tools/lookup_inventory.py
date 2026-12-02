"""Ручка `lookup_inventory`: остаток товара на складе."""

from __future__ import annotations

from jericho.core import Risk, Tool, ToolDescription, ToolRequest, ToolResult
from pydantic import Field

from nordwaren.skills.nordwaren.application.inventory import StockDesk


class LookupInventoryRequest(ToolRequest):
    asked: str = Field(min_length=1, max_length=100, description="Как клиент назвал товар — его словами, например «электрочайники».")
    sku: str | None = Field(
        default=None, pattern=r"^[A-Z]{3}-\d{4}$",
        description="Артикул из списка товаров в руководстве навыка, например BYT-2001. Подходящего товара в списке нет — не передавай.",
    )
    needed: int | None = Field(default=None, ge=1, le=100_000, description="Сколько штук нужно клиенту, если он назвал число.")


class LookupInventory(Tool[LookupInventoryRequest]):
    name = "lookup_inventory"
    request_type = LookupInventoryRequest
    risk = Risk.READ
    description = ToolDescription(
        when="клиент спрашивает, есть ли товар, сколько его на складе, хватит ли нужного количества.",
        does="читает остаток из таблицы склада по артикулу; ничего не резервирует и не заказывает.",
        returns='{"ok": true, "stock": available|short|zero|not_in_catalog, "say": фраза клиенту с числом из таблицы, sku, name, quantity}.',
        refusals="unknown_sku — артикула нет в каталоге; source_unavailable — склад не отвечает, остаток не называть.",
    )

    def __init__(self, desk: StockDesk) -> None:
        self._desk = desk

    def _run(self, request: LookupInventoryRequest) -> ToolResult:
        answer = self._desk.answer(request.asked, request.sku, request.needed)
        product = answer.product
        return ToolResult.success(
            stock=answer.stock.value, say=answer.say,
            sku=product.sku if product else None, name=product.name if product else None,
            quantity=product.quantity if product else None,
        )
