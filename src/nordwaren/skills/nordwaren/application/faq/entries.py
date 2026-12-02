"""Единица FAQ — пара «вопрос + ответ» целиком: условие не разрезается между кусками."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class FaqEntry:
    faq_id: str
    section: str
    question: str
    answer: str
    assistant_limit: str = ""     # чего документ обещает от голосового ассистента, а этот ассистент не умеет

    @property
    def text(self) -> str:
        """Что ищется по смыслу: раздел, вопрос и ответ."""
        return f"{self.section}. {self.question} {self.answer}"


@dataclass(frozen=True, slots=True)
class FaqHit:
    entry: FaqEntry
    score: float                  # близость по смыслу, косинус: больше — ближе


class FaqUnavailable(Exception):
    """Векторная база или модель эмбеддингов не ответили."""


class FaqIndex(Protocol):
    def search(self, question: str, limit: int) -> Sequence[FaqHit]:
        """Ближайшие пары по смыслу, лучшая первой. Сбой — `FaqUnavailable`."""
        ...


def load_entries(path: Path) -> tuple[str, tuple[FaqEntry, ...]]:
    """Хеш исходного PDF и пары FAQ из `faq.json`, который собран из него."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["source_sha256"], tuple(FaqEntry(**item) for item in data["items"])
