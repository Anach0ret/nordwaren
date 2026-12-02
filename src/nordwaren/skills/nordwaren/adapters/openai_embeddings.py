"""Эмбеддинги по протоколу OpenAI: Gemini (`gemini-embedding-001`) через его OpenAI-совместимый адрес, раньше — OpenRouter."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from openai import OpenAI, OpenAIError

from nordwaren.skills.nordwaren.application.faq import FaqUnavailable


class OpenAiEmbedder:
    """Ключ читается при первом тексте: сборка ассистента без ключа не падает, падает поиск — с подсказкой."""

    def __init__(self, api_key: Callable[[], str | None], model: str, dimension: int, base_url: str, key_hint: str) -> None:
        self.model, self.dimension = model, dimension
        self._api_key, self._base_url, self._key_hint = api_key, base_url, key_hint
        self._client: OpenAI | None = None

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            response = self._openai().embeddings.create(model=self.model, input=list(texts), dimensions=self.dimension)
        except OpenAIError as error:
            raise FaqUnavailable(f"эмбеддинги {self.model}: {error}") from error
        vectors = [item.embedding for item in response.data]     # порядок — как у текстов; Gemini не заполняет `index`
        if len(vectors) != len(texts) or any(len(vector) != self.dimension for vector in vectors):
            raise FaqUnavailable(f"эмбеддинги {self.model}: ждали {len(texts)} векторов по {self.dimension}, пришло иначе")
        return vectors

    def _openai(self) -> OpenAI:
        if self._client is None:
            key = self._api_key()
            if not key:
                raise FaqUnavailable(self._key_hint)
            self._client = OpenAI(api_key=key, base_url=self._base_url)
        return self._client
