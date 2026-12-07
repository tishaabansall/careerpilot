"""JobGraph service configuration."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class JobGraphSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "JobGraph Search Engine"
    jobgraph_api_key: str = "dev-jobgraph-internal-key-2026"
    jobgraph_database_url: str = "sqlite+aiosqlite:///./jobgraph.db"
    embedding_provider: str = "sentence_transformers"
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    enable_reranker: bool = True

    @property
    def is_postgres(self) -> bool:
        return self.jobgraph_database_url.startswith("postgresql")


@lru_cache
def get_settings() -> JobGraphSettings:
    return JobGraphSettings()
