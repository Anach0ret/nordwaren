"""Раздел настроек навыка nordwaren: где лежит FAQ и чем он ищется — наш стек из Проекта 9 (скилл rag-ingest)."""

from __future__ import annotations

from jericho.core import SkillSettings


class NordwarenSettings(SkillSettings):
    # Адрес кластера Qdrant Cloud — коллекция, загруженная командой `nordwaren faq-load`; ключ — секрет `qdrant`.
    # ":memory:" — FAQ грузится из faq.json в память процесса при первом вопросе (вхолостую, проверки).
    faq_qdrant: str = ":memory:"
    faq_collection: str = "nordwaren_faq"
    # Эмбеддинги — OpenRouter, ключ — секрет `openrouter`.
    embedding_model: str = "openai/text-embedding-3-small"
    embedding_dimension: int = 1536
    embedding_base_url: str = "https://openrouter.ai/api/v1"
