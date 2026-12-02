"""Раздел настроек навыка nordwaren: где лежит FAQ и чем он ищется — наш стек из Проекта 9 (скилл rag-ingest)."""

from __future__ import annotations

from jericho.core import SkillSettings


class NordwarenSettings(SkillSettings):
    # Адрес кластера Qdrant Cloud — коллекция, загруженная командой `nordwaren faq-load`.
    # ":memory:" — FAQ грузится из faq.json в память процесса при первом вопросе (вхолостую, проверки).
    faq_qdrant: str = ":memory:"
    faq_collection: str = "nordwaren_faq"
    # Эмбеддинги — Gemini, бесплатный уровень Google AI Studio (решение владельца 02.12.2026). Было: OpenRouter
    # `openai/text-embedding-3-small` — недельный лимит школьного ключа исчерпан. Размер 1536, как в П9.
    embedding_model: str = "gemini-embedding-001"
    embedding_dimension: int = 1536
    embedding_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    # Ключи — как у бэкенда модели каркаса: имя переменной окружения, сам ключ — в связке ключей. Переменные заполняет
    # `__main__.py` из связки при запуске. Через `core.secrets` нельзя: вхолостую (прогон фраз) каркас отдаёт пустые
    # секреты, и FAQ в прогоне отвечал бы «база не отвечает» (замер 02.12.2026).
    embedding_key_env: str = "GEMINI_API_KEY"
    qdrant_key_env: str = "QDRANT_API_KEY"
