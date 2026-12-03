"""Каталог для промпта — из файла, пока ему меньше нескольких минут; остаток ручка читает из таблицы каждый раз.

Каждый вопрос — свой процесс, и перед моделью он читал таблицу ради списка артикулов и названий: ~1,5 с на любом
вопросе, даже про погоду (замер 03.12.2026). Список товаров меняется редко, число — постоянно, поэтому файл служит
только промпту: число из него модели не попадает (`CatalogContext` выводит артикул, название и категорию).
Цена — новый товар из таблицы появится в промпте с опозданием до срока хранения. Сбой источника не запоминается.
"""

from __future__ import annotations

import json
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path

from jericho.core import ForeignText

from nordwaren.skills.nordwaren.application.inventory import Inventory, Product


class StoredCatalog:
    def __init__(
        self, source: Inventory, file: Path, seconds: float, foreign: ForeignText, origin: str,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._source = source
        self._file = file
        self._seconds = seconds
        self._foreign = foreign
        self._origin = origin
        self._clock = clock

    def products(self) -> Sequence[Product]:
        stored = self._stored()
        if stored is not None:
            self._foreign.read_from(self._origin)      # из файла — но текст всё равно чужой, из таблицы
            return stored
        products = self._source.products()
        self._store(products)
        return products

    def _stored(self) -> tuple[Product, ...] | None:
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
            if self._clock() - float(data["read_at"]) >= self._seconds:
                return None
            return tuple(Product(**item) for item in data["products"])
        except (OSError, ValueError, KeyError, TypeError):
            return None                                 # нет файла, устарел формат, повреждён — читаем источник

    def _store(self, products: Sequence[Product]) -> None:
        """Запись через временный файл и замену: два вопроса подряд не увидят половину файла."""
        self._file.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"read_at": self._clock(), "products": [asdict(product) for product in products]}, ensure_ascii=False)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self._file.parent, suffix=".tmp", delete=False) as tmp:
            tmp.write(payload)
        Path(tmp.name).replace(self._file)
