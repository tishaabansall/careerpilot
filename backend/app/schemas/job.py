"""Pydantic schemas for jobs, hybrid search, personalized recommendations, saved jobs, feedback, and applications."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class JobSkillSchema(BaseModel):
    name: str
    requirement_type: str = "required"
    weight: float = 1.0


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    company: str
    location: str
    work_mode: str
    job_type: str
    experience_level: str
    min_experience_years: float
    max_experience_years: Optional[float]
    compensation_min: Optional[float]
    compensation_max: Optional[float]
    compensation_currency: str
    compensation_period: str
    is_unpaid: bool
    industry: str
    job_family: str
    freshness_status: str
    is_synthetic: bool
    source: str
    posted_at: datetime
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)


class JobDetail(JobSummary):
    company_description: Optional[str] = None
    description: str
    responsibilities: list[str] = Field(default_factory=list)
    required_qualifications: list[str] = Field(default_factory=list)
    preferred_qualifications: list[str] = Field(default_factory=list)
    application_url: Optional[str] = None
    application_deadline: Optional[datetime] = None


class ScoreBreakdown(BaseModel):
    overall_score: float
    skills_match: float
    semantic_relevance: float
    experience_compatibility: float
    location_preference: float
    role_preference: float
    stipend_preference: float


class RetrievalMetadata(BaseModel):
    dense_score: float = 0.0
    dense_rank: Optional[int] = None
    sparse_score: float = 0.0
    sparse_rank: Optional[int] = None
    rrf_score: float = 0.0
    rerank_score: Optional[float] = None
    latency_ms: float = 0.0


class JobRecommendation(BaseModel):
    job: JobSummary
    scores: ScoreBreakdown
    matching_skills: list[str] = Field(default_factory=list)
    missing_required_skills: list[str] = Field(default_factory=list)
    missing_preferred_skills: list[str] = Field(default_factory=list)
    matching_preferences: list[str] = Field(default_factory=list)
    potential_concerns: list[str] = Field(default_factory=list)
    why_matches: list[str] = Field(default_factory=list)
    what_could_reduce_chances: list[str] = Field(default_factory=list)
    explanation: str
    retrieval_metadata: RetrievalMetadata
    is_saved: bool = False


class JobSearchFilters(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    job_type: Optional[str] = None
    experience_level: Optional[str] = None
    min_compensation: Optional[float] = None
    work_mode: Optional[str] = None
    required_skills: list[str] = Field(default_factory=list)
    industry: Optional[str] = None
    posted_within_days: Optional[int] = None
    exclude_unpaid: bool = False


class JobSearchRequest(BaseModel):
    query: str = ""
    filters: JobSearchFilters = Field(default_factory=JobSearchFilters)
    retrieval_method: str = "hybrid_reranked"  # keyword | semantic | hybrid | hybrid_reranked
    sort_by: str = "best_match"  # best_match | recent | highest_stipend | relevance
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    personalize: bool = True


class JobSearchResponse(BaseModel):
    items: list[JobRecommendation]
    total: int
    page: int
    page_size: int
    latency_ms: float
    retrieval_stats: dict[str, Any] = Field(default_factory=dict)


class SavedJobCreate(BaseModel):
    job_id: str
    notes: Optional[str] = None


class SavedJobItem(BaseModel):
    id: str
    job_id: str
    notes: Optional[str]
    created_at: datetime
    job: JobSummary
    match_score: Optional[float] = None


class JobFeedbackRequest(BaseModel):
    job_id: str
    feedback_type: str
    reason: Optional[str] = None


class ApplicationCreate(BaseModel):
    job_id: str
    status: str = "Interested"
    notes: Optional[str] = None


class ApplicationUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    applied_at: Optional[datetime] = None
    interview_at: Optional[datetime] = None
    follow_up_at: Optional[datetime] = None
    prep_checklist: Optional[list[dict]] = None


class ApplicationItem(BaseModel):
    id: str
    job_id: str
    status: str
    applied_at: Optional[datetime]
    interview_at: Optional[datetime]
    follow_up_at: Optional[datetime]
    notes: Optional[str]
    prep_checklist: list[dict]
    history: list[dict]
    created_at: datetime
    updated_at: datetime
    job: JobSummary


class ApplicationPrepResponse(BaseModel):
    job_id: str
    job_title: str
    company: str
    readiness_score: float
    matching_skills: list[str]
    missing_skills: list[str]
    relevant_projects: list[dict]
    skills_to_emphasize: list[str]
    potential_interview_topics: list[str]
    technical_prep_checklist: list[str]
    behavioral_questions: list[str]
    application_checklist: list[str]
    resume_tailoring_suggestions: list[dict]
