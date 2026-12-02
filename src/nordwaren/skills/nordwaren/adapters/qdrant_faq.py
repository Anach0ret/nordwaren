"""FAQ в Qdrant: вживую — Qdrant Cloud, вхолостую и в тестах — коллекция в памяти процесса."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Protocol

from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from nordwaren.skills.nordwaren.application.faq import FaqEntry, FaqHit, FaqUnavailable


class Embedder(Protocol):
    model: str
    dimension: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Векторы в порядке текстов. Сбой — `FaqUnavailable`."""
        ...


class QdrantFaq:
    """Коллекция FAQ: одна точка — одна пара; в payload — id пары, раздел, тексты и хеш исходного PDF."""

    def __init__(self, client: QdrantClient, collection: str, embedder: Embedder) -> None:
        self._client, self._collection, self._embedder = client, collection, embedder

    def load(self, entries: Sequence[FaqEntry], source_sha256: str) -> int:
        """Пересоздаёт коллекцию из документа целиком: старая версия FAQ не смешивается с новой."""
        if self._client.collection_exists(self._collection):
            self._client.delete_collection(self._collection)
        self._client.create_collection(
            self._collection, vectors_config=models.VectorParams(size=self._embedder.dimension, distance=models.Distance.COSINE),
        )
        vectors = self._embedder.embed([entry.text for entry in entries])
        self._client.upsert(self._collection, [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"nordwaren-faq:{entry.faq_id}")), vector=vector,
                payload={
                    "faq_id": entry.faq_id, "section": entry.section, "question": entry.question, "answer": entry.answer,
                    "assistant_limit": entry.assistant_limit, "source_sha256": source_sha256, "embedding_model": self._embedder.model,
                },
            )
            for entry, vector in zip(entries, vectors, strict=True)
        ])
        return len(entries)

    def search(self, question: str, limit: int) -> Sequence[FaqHit]:
        try:
            [vector] = self._embedder.embed([question])
            points = self._client.query_points(self._collection, query=vector, limit=limit, with_payload=True).points
        except (ResponseHandlingException, UnexpectedResponse, ValueError, OSError) as error:
            raise FaqUnavailable(str(error)) from error
        return tuple(FaqHit(self._entry(point.payload or {}), point.score) for point in points)

    @staticmethod
    def _entry(payload: dict[str, object]) -> FaqEntry:
        return FaqEntry(*(str(payload.get(key, "")) for key in ("faq_id", "section", "question", "answer", "assistant_limit")))


class PreloadedFaq:
    """Коллекция в памяти процесса: документ загружается при первом вопросе — «вхолостую», проверки, работа без сервера."""

    def __init__(self, faq: QdrantFaq, entries: Sequence[FaqEntry], source_sha256: str) -> None:
        self._faq, self._entries, self._sha = faq, entries, source_sha256
        self._loaded = False

    def search(self, question: str, limit: int) -> Sequence[FaqHit]:
        if not self._loaded:
            self._faq.load(self._entries, self._sha)
            self._loaded = True
        return self._faq.search(question, limit)
