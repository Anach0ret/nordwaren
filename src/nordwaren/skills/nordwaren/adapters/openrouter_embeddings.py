"""Эмбеддинги через OpenRouter — как в Проекте 9: `openai/text-embedding-3-small`, 1536 (скилл rag-ingest)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from openai import OpenAI, OpenAIError

from nordwaren.skills.nordwaren.application.faq import FaqUnavailable

KEY_HINT = "нет ключа OpenRouter: uv run keyring set jericho-nordwaren openrouter"


class OpenRouterEmbedder:
    """Ключ читается при первом тексте: сборка ассистента без ключа не падает, падает поиск — с подсказкой."""

    def __init__(self, api_key: Callable[[], str | None], model: str, dimension: int, base_url: str) -> None:
        self.model, self.dimension = model, dimension
        self._api_key, self._base_url = api_key, base_url
        self._client: OpenAI | None = None

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            response = self._openai().embeddings.create(model=self.model, input=list(texts), dimensions=self.dimension)
        except OpenAIError as error:
            raise FaqUnavailable(f"OpenRouter: {error}") from error
        return [item.embedding for item in sorted(response.data, key=lambda item: item.index)]

    def _openai(self) -> OpenAI:
        if self._client is None:
            key = self._api_key()
            if not key:
                raise FaqUnavailable(KEY_HINT)
            self._client = OpenAI(api_key=key, base_url=self._base_url)
        return self._client
