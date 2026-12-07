"""Pydantic schemas for JobGraph API contracts."""

from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class SearchFilters(BaseModel):
    locations: list[str] = Field(default_factory=list)
    employment_type: list[str] = Field(default_factory=list)
    work_mode: list[str] = Field(default_factory=list)
    min_stipend: Optional[float] = None
    exclude_unpaid: bool = False
    experience_level: Optional[str] = None
    skills: list[str] = Field(default_factory=list)
    include_expired: bool = False


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    retrieval_method: Literal["keyword", "semantic", "hybrid", "hybrid_reranked"] = "hybrid_reranked"
    top_k: int = Field(default=20, ge=1, le=100)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class RetrievalMetadata(BaseModel):
    keyword_rank: Optional[int] = None
    semantic_rank: Optional[int] = None
    bm25_score: Optional[float] = None
    semantic_score: Optional[float] = None
    rrf_score: Optional[float] = None
    reranker_score: Optional[float] = None


class JobResultItem(BaseModel):
    job_id: str
    title: str
    company: str
    location: str
    employment_type: str
    work_mode: str
    experience_level: str
    compensation_min: Optional[float] = None
    compensation_max: Optional[float] = None
    compensation_currency: str = "INR"
    compensation_period: str = "month"
    is_unpaid: bool = False
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    job_description: str
    responsibilities: list[str] = Field(default_factory=list)
    application_url: Optional[str] = None
    source: str
    is_synthetic: bool
    status: str
    posted_at: datetime
    expires_at: Optional[datetime] = None
    retrieval_metadata: RetrievalMetadata = Field(default_factory=RetrievalMetadata)


class SearchResponse(BaseModel):
    query: str
    retrieval_method: str
    total_results: int
    page: int = 1
    page_size: int = 20
    latency_ms: float
    results: list[JobResultItem]


class CompareMethodResult(BaseModel):
    method: str
    latency_ms: float
    total_results: int
    top_job_ids: list[str]


class CompareResponse(BaseModel):
    query: str
    comparisons: list[CompareMethodResult]


class IngestionRequest(BaseModel):
    source_path: Optional[str] = None
    source_name: str = "jobs_5000_jsonl"
    is_synthetic: bool = False
    limit: Optional[int] = None


class IngestionStatusResponse(BaseModel):
    run_id: str
    source: str
    status: str
    records_processed: int
    records_inserted: int
    records_updated: int
    records_skipped: int
    started_at: datetime
    completed_at: Optional[datetime] = None


class IndexStatsResponse(BaseModel):
    total_jobs: int
    active_jobs: int
    expired_jobs: int
    total_embeddings: int
    embedding_model: str
    embedding_dim: int


class EvaluationMetricsItem(BaseModel):
    method: str
    precision_at_5: float
    recall_at_5: float
    mrr: float
    ndcg_at_5: float
    p50_latency_ms: float
    p95_latency_ms: float


class EvaluationResponse(BaseModel):
    dataset_queries: int
    evaluated_at: datetime
    metrics: list[EvaluationMetricsItem]
