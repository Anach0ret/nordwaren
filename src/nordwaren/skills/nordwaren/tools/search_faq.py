"""Ручка `search_faq`: условия заказа, оплаты, доставки, самовывоза и возврата из документа Nordwaren."""

from __future__ import annotations

from jericho.core import Risk, Tool, ToolDescription, ToolRequest, ToolResult
from pydantic import Field

from nordwaren.skills.nordwaren.application.faq import NO_BASIS, FaqDesk


class SearchFaqRequest(ToolRequest):
    question: str = Field(
        min_length=3, max_length=300,
        description="Вопрос клиента одной фразой по-русски, без приветствий, например «сколько стоит доставка по Германии».",
    )


class SearchFaq(Tool[SearchFaqRequest]):
    name = "search_faq"
    request_type = SearchFaqRequest
    risk = Risk.READ
    description = ToolDescription(
        when="клиент спрашивает об условиях: заказ, изменение и отмена, оплата, доставка, сроки, самовывоз, возврат и обмен.",
        does="ищет в документе FAQ Nordwaren до четырёх ближайших пар «вопрос — ответ».",
        returns='{"ok": true, "candidates": [{faq_id, section, question, answer, assistant_limit}], "no_basis_say": фраза, если прямого ответа среди них нет}.',
        refusals="source_unavailable — база условий не отвечает, условия не называть.",
    )

    def __init__(self, desk: FaqDesk) -> None:
        self._desk = desk

    def _run(self, request: SearchFaqRequest) -> ToolResult:
        hits = self._desk.candidates(request.question)
        return ToolResult.success(
            candidates=[
                {"faq_id": h.entry.faq_id, "section": h.entry.section, "question": h.entry.question,
                 "answer": h.entry.answer, "assistant_limit": h.entry.assistant_limit}
                for h in hits
            ],
            no_basis_say=NO_BASIS,
        )
