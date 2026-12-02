"""Ответ по FAQ. Поиск отдаёт ближайшие пары; есть ли среди них прямой ответ — вопрос смысла, его решает модель.

Порог близости основанием не служит: замер 02.12.2026 на 17 парах — у e5-large верные ответы 0,80–0,90,
посторонние вопросы 0,75–0,86. Вживую (OpenRouter text-embedding-3-small, Qdrant Cloud, 02.12): верная первая 12/15,
в тройке 14/15, в четвёрке 15/15 — «заплатить курьеру наличными» нашёл payment-2 четвёртым. Поэтому кандидатов четыре.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from jericho.core import ToolRefusal

from nordwaren.skills.nordwaren.application.faq.entries import FaqHit, FaqIndex, FaqUnavailable

log = logging.getLogger(__name__)

NO_BASIS = "В наших условиях ответа на этот вопрос нет. Уточните, пожалуйста, в службе поддержки."


class FaqDesk:
    def __init__(self, index: FaqIndex, limit: int = 4) -> None:
        self._index, self._limit = index, limit

    def candidates(self, question: str) -> Sequence[FaqHit]:
        try:
            return self._index.search(question, self._limit)
        except FaqUnavailable as error:
            log.warning("FAQ недоступен: %s", error)        # модели — только код отказа, причина — в журнал
            raise ToolRefusal("source_unavailable", подсказка="База условий сейчас не отвечает: извинись и попроси повторить позже. Условия не называй по памяти.") from error
