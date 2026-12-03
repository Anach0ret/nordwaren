"""Команда `nordwaren faq-load`: загрузить FAQ из faq.json в коллекцию Qdrant заново."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from nordwaren.skills.nordwaren.application.faq import FaqUnavailable, load_entries

if TYPE_CHECKING:
    from nordwaren.skills.nordwaren.adapters.qdrant_faq import QdrantFaq


class FaqLoad:
    name = "faq-load"
    help = "загрузить FAQ Nordwaren (faq.json) в коллекцию Qdrant заново"

    def __init__(self, faq: Callable[[], QdrantFaq], data: Path, target: str) -> None:
        self._faq, self._data, self._target = faq, data, target

    def configure(self, parser: argparse.ArgumentParser) -> None:
        """Параметров нет: куда грузить — в настройках навыка (`faq_qdrant`, `faq_collection`)."""

    def run(self, args: argparse.Namespace) -> None:
        if self._target == ":memory:":
            raise SystemExit("faq_qdrant = \":memory:\": загружать некуда. Укажите адрес кластера Qdrant Cloud (nordwaren.faq_qdrant в local.toml)")
        sha, entries = load_entries(self._data)
        try:
            count = self._faq().load(entries, sha)
        except FaqUnavailable as error:
            raise SystemExit(f"FAQ не загружен — {error}") from error
        print(f"FAQ загружен: {count} пар в {self._target}; источник sha256 {sha[:12]}…")
