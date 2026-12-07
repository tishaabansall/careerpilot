"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings backed by environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "CareerPilot AI"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api"
    frontend_url: str = "http://localhost:5173"
    cors_origins: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        ]
    )

    # Security & Authentication
    secret_key: str = "dev-only-change-me-in-production-careerpilot-secret-key-2026"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    refresh_token_expire_days: int = 7
    upload_dir: str = "uploads/resumes"
    max_resume_size_mb: int = 5

    # Database
    database_url: str = "sqlite+aiosqlite:///./careerpilot.db"
    sync_database_url: str = "sqlite:///./careerpilot.db"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    enable_redis_cache: bool = True

    # LLM
    llm_provider: str = "openai"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_temperature: float = 0.2
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 2

    # Embeddings & Reranker
    embedding_provider: str = "sentence_transformers"
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384
    reranker_provider: str = "cross_encoder"
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    enable_reranker: bool = True

    # Recommendation Ranking Weights
    weight_skills: float = 0.35
    weight_semantic: float = 0.25
    weight_experience: float = 0.15
    weight_location: float = 0.10
    weight_role: float = 0.10
    weight_stipend: float = 0.05

    # Rate Limiting & Logging
    rate_limit_per_minute: int = 120
    log_level: str = "INFO"
    log_json: bool = False

    # JobGraph Search Engine Integration
    jobgraph_enabled: bool = True
    jobgraph_base_url: str = "http://127.0.0.1:8001"
    jobgraph_api_key: str = "dev-jobgraph-internal-key-2026"
    jobgraph_timeout: float = 10.0

    # JobGraph Integration
    jobgraph_base_url: str = "http://localhost:8001"
    jobgraph_api_key: str = "jobgraph-dev-api-key-2026"
    jobgraph_timeout: float = 5.0
    jobgraph_enabled: bool = False

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: object) -> List[str]:
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                import json

                return json.loads(v)
            return [item.strip() for item in v.split(",") if item.strip()]
        return list(v)  # type: ignore[arg-type]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def is_llm_configured(self) -> bool:
        return self.llm_provider == "openai" and bool(self.openai_api_key.strip())

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def ranking_weights(self) -> dict[str, float]:
        return {
            "skills": self.weight_skills,
            "semantic": self.weight_semantic,
            "experience": self.weight_experience,
            "location": self.weight_location,
            "role": self.weight_role,
            "stipend": self.weight_stipend,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
