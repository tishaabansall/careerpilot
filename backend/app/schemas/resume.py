"""Pydantic schemas for structured resume extraction and resume API endpoints."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ExtractedSkill(BaseModel):
    name: str
    category: str = "Technical"
    proficiency: str = "Intermediate"
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    is_inferred: bool = False


class ExtractedEducation(BaseModel):
    degree: str
    field: Optional[str] = None
    institution: str
    graduation_year: Optional[int] = None
    gpa: Optional[str] = None


class ExtractedProject(BaseModel):
    title: str
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    url: Optional[str] = None


class ExtractedExperience(BaseModel):
    title: str
    company: str
    duration: Optional[str] = None
    description: str = ""
    is_internship: bool = False


class ResumeStructuredExtraction(BaseModel):
    """Strict validated schema for LLM/parser resume extraction."""

    candidate_summary: str
    skills: list[ExtractedSkill] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    education: list[ExtractedEducation] = Field(default_factory=list)
    projects: list[ExtractedProject] = Field(default_factory=list)
    experience: list[ExtractedExperience] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    relevant_coursework: list[str] = Field(default_factory=list)
    preferred_roles: list[str] = Field(default_factory=list)
    experience_level: str = "Internship"
    experience_years: float = 0.0
    missing_information: list[str] = Field(default_factory=list)
    extraction_confidence: float = Field(default=0.85, ge=0.0, le=1.0)


class ResumeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    filename: str
    file_size_bytes: int
    extraction_method: str
    analysis_status: str
    analysis_error: Optional[str]
    structured_data: Optional[ResumeStructuredExtraction] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime
