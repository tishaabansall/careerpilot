"""JobGraph API v1 Pydantic contracts."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class SearchFilters(BaseModel):
    locations: list[str] = Field(default_factory=list)
    employment_type: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    min_stipend: Optional[float] = None
    experience_level: Optional[str] = None
    required_skills: list[str] = Field(default_factory=list)
    industry: Optional[str] = None
    company: Optional[str] = None
    exclude_unpaid: bool = False
    posted_within_days: Optional[int] = None
    include_expired: bool = False


class SearchRequest(BaseModel):
    query: str = ""
    filters: SearchFilters = Field(default_factory=SearchFilters)
    retrieval_method: Literal["keyword", "semantic", "hybrid", "hybrid_reranked"] = "hybrid_reranked"
    top_k: int = Field(default=20, ge=1, le=100)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class RetrievalMetadata(BaseModel):
    keyword_rank: Optional[int] = None
    keyword_score: float = 0.0
    semantic_rank: Optional[int] = None
    semantic_score: float = 0.0
    rrf_score: float = 0.0
    reranker_score: Optional[float] = None


class JGJobResult(BaseModel):
    job_id: str
    title: str
    company: str
    company_description: Optional[str] = None
    location: str
    work_mode: str
    employment_type: str
    experience_level: str
    min_experience_years: float
    max_experience_years: Optional[float] = None
    compensation_min: Optional[float] = None
    compensation_max: Optional[float] = None
    compensation_currency: str = "INR"
    compensation_period: str = "month"
    is_unpaid: bool = False
    industry: str
    job_family: str
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    job_description: str
    application_url: Optional[str] = None
    source: str
    is_synthetic: bool = False
    status: str = "active"
    posted_at: datetime
    expires_at: Optional[datetime] = None
    retrieval_metadata: RetrievalMetadata = Field(default_factory=RetrievalMetadata)


class SearchResponse(BaseModel):
    query: str
    retrieval_method: str
    total_results: int
    page: int
    page_size: int
    latency_ms: float
    results: list[JGJobResult]


class CompareMethodsRequest(BaseModel):
    query: str
    filters: SearchFilters = Field(default_factory=SearchFilters)
    top_k: int = Field(default=5, ge=1, le=20)


class IngestionRunRequest(BaseModel):
    source: str = "data/jobs_5000.jsonl"
    mark_expired: bool = True
    limit: Optional[int] = None
