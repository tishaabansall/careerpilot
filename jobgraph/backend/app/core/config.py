"""JobGraph standalone search engine configuration."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "JobGraph Search Engine"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Service-to-service auth
    jobgraph_api_key: str = "jobgraph-dev-api-key-2026"

    # Database (PostgreSQL + pgvector in prod, SQLite fallback in dev/tests)
    database_url: str = "sqlite+aiosqlite:///./jobgraph.db"
    sync_database_url: str = "sqlite:///./jobgraph.db"

    # Embedding & Reranking
    embedding_provider: str = "local_hash"
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384
    reranker_provider: str = "cross_encoder"
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    enable_reranker: bool = True

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
