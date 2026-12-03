"""Каталог для промпта из файла: свежий — без чтения таблицы, устаревший или битый — из источника, сбой не пишется."""

from __future__ import annotations

from pathlib import Path

import pytest
from jericho.core import ForeignText

from nordwaren.skills.nordwaren.adapters.stored_catalog import StoredCatalog
from nordwaren.skills.nordwaren.application.inventory import InventoryUnavailable, Product

KETTLE = Product("BYT-2001", "Чайник электрический 1.7л", "Быт", 27, "18.90")
LAMP = Product("ELK-1001", "Настольная лампа LED 10W", "Электроника", 42, "24.50")


class Source:
    def __init__(self, *replies: tuple[Product, ...] | Exception) -> None:
        self.replies, self.reads = list(replies), 0

    def products(self) -> tuple[Product, ...]:
        self.reads += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def catalog(source: Source, file: Path, clock: Clock) -> StoredCatalog:
    return StoredCatalog(source, file, 300, ForeignText(), "sheets", clock)


def test_next_question_within_five_minutes_does_not_read_the_table(tmp_path: Path) -> None:
    source, clock, file = Source((KETTLE,), (KETTLE, LAMP)), Clock(), tmp_path / "catalog.json"

    assert catalog(source, file, clock).products() == (KETTLE,)
    clock.now += 299
    assert catalog(source, file, clock).products() == (KETTLE,) and source.reads == 1    # новый процесс — тот же файл
    clock.now += 1
    assert catalog(source, file, clock).products() == (KETTLE, LAMP) and source.reads == 2


def test_failure_is_not_stored_and_broken_file_is_read_again(tmp_path: Path) -> None:
    file = tmp_path / "catalog.json"
    source = Source(InventoryUnavailable("сеть"), (KETTLE,))

    with pytest.raises(InventoryUnavailable):
        catalog(source, file, Clock()).products()
    assert not file.exists()
    file.write_text("не json", encoding="utf-8")
    assert catalog(source, file, Clock()).products() == (KETTLE,)
