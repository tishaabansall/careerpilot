"""Pydantic schemas for LangGraph agent, persistent memory, skill gap, roadmaps, and evaluation."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[str] = None


class ToolActivity(BaseModel):
    tool_name: str
    label: str
    status: str
    latency_ms: float
    args_summary: dict[str, Any] = Field(default_factory=dict)


class AgentChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    reply: str
    tool_activities: list[ToolActivity] = Field(default_factory=list)
    recommended_jobs: list[dict[str, Any]] = Field(default_factory=list)
    memory_updates: list[str] = Field(default_factory=list)
    latency_ms: float
    provider_mode: str


class MessageSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    tool_calls: list[dict]
    recommended_jobs: list[dict]
    latency_ms: Optional[float]
    created_at: datetime


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[MessageSchema] = Field(default_factory=list)


class MemoryCreateRequest(BaseModel):
    category: str = "explicit_preference"
    memory_key: str
    content: str
    structured_value: Optional[dict[str, Any]] = None


class MemoryUpdateRequest(BaseModel):
    content: Optional[str] = None
    structured_value: Optional[dict[str, Any]] = None


class MemoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    category: str
    memory_key: str
    content: str
    structured_value: Optional[dict[str, Any]]
    is_explicit: bool
    confidence: float
    source: str
    created_at: datetime
    updated_at: datetime


class SkillGapAnalyzeRequest(BaseModel):
    job_id: str
    create_roadmap: bool = True


class SkillGapItem(BaseModel):
    skill_name: str
    requirement_type: str
    priority_tier: str
    importance_score: float
    estimated_hours: int
    why_it_matters: str
    prerequisites: list[str]
    practical_exercises: list[str]
    project_suggestion: str


class SkillGapAnalysisResponse(BaseModel):
    job_id: str
    job_title: str
    company: str
    readiness_score: float
    matching_skills: list[str]
    missing_required: list[SkillGapItem]
    missing_preferred: list[SkillGapItem]
    roadmap_id: Optional[str] = None


class MilestoneSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    skill_name: str
    priority_tier: str
    sequence_order: int
    why_it_matters: str
    prerequisites: list[str]
    practical_exercises: list[str]
    project_suggestion: str
    estimated_hours: int
    is_completed: bool
    completed_at: Optional[datetime]


class RoadmapSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    job_id: Optional[str]
    title: str
    target_role: str
    readiness_score: float
    summary: str
    created_at: datetime
    milestones: list[MilestoneSchema] = Field(default_factory=list)


class MilestoneToggleRequest(BaseModel):
    is_completed: bool


class EvaluationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_type: str
    dataset_name: str
    metrics: dict[str, Any]
    details: dict[str, Any]
    duration_ms: float
    created_at: datetime
