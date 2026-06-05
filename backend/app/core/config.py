"""
core/config.py
--------------
Central settings loaded from .env using pydantic-settings.
Every part of the app imports `settings` from here — never reads os.environ directly.
This gives us type safety, validation, and a single source of truth.
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ── LLM ──────────────────────────────────────────
    openai_api_key: str
    openai_embedding_model: str = "text-embedding-3-small"
    openai_chat_model: str = "gpt-4o"

    # ── Reranker ─────────────────────────────────────
    cohere_api_key: str = ""
    embedding_provider: str = "cohere"
    groq_api_key: str = ""
    groq_chat_model: str = "llama-3.3-70b-versatile"

    # ── Groq (free LLM) ──────────────────────────────
    groq_api_key: str = ""
    groq_chat_model: str = "llama3-70b-8192"

    # ── Vector DB ────────────────────────────────────
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "medirag_docs"

    # ── Supabase ─────────────────────────────────────
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_anon_key: str = ""
    database_url: str = ""

    # ── PubMed ───────────────────────────────────────
    pubmed_email: str = "medirag@example.com"

    # ── RAG Hyperparams ──────────────────────────────
    chunk_size: int = 512          # tokens per chunk
    chunk_overlap: int = 50        # token overlap between chunks
    top_k_retrieval: int = 10      # docs fetched from vector DB
    top_k_rerank: int = 4          # docs kept after reranking

    # ── App ───────────────────────────────────────────
    environment: str = "development"
    secret_key: str = "change-me"
    allowed_origins: str = "http://localhost:3000"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",")]


@lru_cache()          # called once, cached forever — no file re-reads on every request
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
