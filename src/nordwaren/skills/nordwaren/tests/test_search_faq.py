"""FAQ: единица — пара целиком, у каждой id и хеш источника; сбой базы — без условий «по памяти»."""

import zlib
from collections import Counter
from collections.abc import Sequence

import pytest
from jericho.core.testing import execute
from qdrant_client import QdrantClient

from nordwaren.skills.nordwaren.adapters.openrouter_embeddings import OpenRouterEmbedder
from nordwaren.skills.nordwaren.adapters.qdrant_faq import PreloadedFaq, QdrantFaq
from nordwaren.skills.nordwaren.application.faq import NO_BASIS, FaqDesk, FaqHit, FaqUnavailable, load_entries
from nordwaren.skills.nordwaren.skill import FAQ_DATA
from nordwaren.skills.nordwaren.tools.search_faq import SearchFaq


class WordsEmbedder:
    """Подмена модели: вектор из слов текста. Проверяет механику Qdrant, а не качество поиска."""

    model, dimension = "words", 128

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._words(text) for text in texts]

    def _words(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in text.lower().replace("?", " ").replace(".", " ").replace(",", " ").split():
            vector[zlib.crc32(word.encode()) % self.dimension] += 1.0
        return vector


@pytest.fixture
def faq() -> QdrantFaq:
    return QdrantFaq(QdrantClient(":memory:"), "faq", WordsEmbedder())


def preloaded(faq: QdrantFaq) -> PreloadedFaq:
    sha, entries = load_entries(FAQ_DATA)
    return PreloadedFaq(faq, entries, sha)


def test_document_has_17_pairs_in_five_sections() -> None:
    sha, entries = load_entries(FAQ_DATA)
    assert len(sha) == 64
    assert Counter(e.faq_id.split("-")[0] for e in entries) == {"order": 4, "payment": 3, "delivery": 5, "pickup": 2, "returns": 3}
    assert len({e.faq_id for e in entries}) == 17
    assert all(e.question.endswith("?") and e.answer for e in entries)


def test_pairs_the_assistant_cannot_fulfil_carry_a_limit() -> None:
    _, entries = load_entries(FAQ_DATA)
    assert {e.faq_id for e in entries if e.assistant_limit} == {"order-1", "delivery-4"}


def test_tool_returns_up_to_four_whole_pairs(faq: QdrantFaq) -> None:
    result = execute(SearchFaq(FaqDesk(preloaded(faq))), {"question": "Сколько стоит доставка по Германии?"})
    assert result.ok
    candidates = result.data["candidates"]
    assert isinstance(candidates, list)
    assert len(candidates) == 4
    assert candidates[0]["faq_id"] == "delivery-1"
    assert "4,90 евро" in candidates[0]["answer"]
    assert "от 50 евро доставка бесплатная" in candidates[0]["answer"]
    assert result.data["no_basis_say"] == NO_BASIS


def test_reload_replaces_the_collection(faq: QdrantFaq) -> None:
    sha, entries = load_entries(FAQ_DATA)
    faq.load(entries, sha)
    assert faq.load(entries[:2], sha) == 2
    assert {hit.entry.faq_id for hit in faq.search("заказ", 10)} == {"order-1", "order-2"}


class DownIndex:
    def search(self, question: str, limit: int) -> Sequence[FaqHit]:
        raise FaqUnavailable("connection refused")


def test_unavailable_base_gives_no_conditions() -> None:
    result = execute(SearchFaq(FaqDesk(DownIndex())), {"question": "сколько стоит доставка"})
    assert result.error == "source_unavailable"
    assert "candidates" not in result.data


@pytest.mark.parametrize("arguments", [{"question": "да"}, {"question": "доставка", "faq_id": "delivery-1"}])
def test_question_is_validated(faq: QdrantFaq, arguments: dict[str, object]) -> None:
    assert execute(SearchFaq(FaqDesk(preloaded(faq))), arguments).error == "invalid_parameters"


def test_missing_openrouter_key_says_what_to_do() -> None:
    faq = QdrantFaq(QdrantClient(":memory:"), "faq", OpenRouterEmbedder(lambda: None, "openai/text-embedding-3-small", 1536, "http://localhost"))
    result = execute(SearchFaq(FaqDesk(preloaded(faq))), {"question": "сколько стоит доставка"})
    assert result.error == "source_unavailable"


def test_wrong_collection_size_is_unavailable_not_a_crash() -> None:
    client = QdrantClient(":memory:")
    sha, entries = load_entries(FAQ_DATA)
    QdrantFaq(client, "faq", WordsEmbedder()).load(entries, sha)
    class Wide(WordsEmbedder):
        dimension = 256
    with pytest.raises(FaqUnavailable):
        QdrantFaq(client, "faq", Wide()).search("доставка", 3)
