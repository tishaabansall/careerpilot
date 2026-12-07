"""Pydantic schemas for authentication, user profiles, onboarding, and preferences."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    email: EmailStr
    reset_token: str
    new_password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    is_active: bool
    onboarding_completed: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class SkillInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = "Technical"
    proficiency: str = "Intermediate"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    is_inferred: bool = False


class EducationInput(BaseModel):
    degree: str
    field_of_study: Optional[str] = None
    institution: str
    graduation_year: Optional[int] = None
    gpa: Optional[str] = None


class ProjectInput(BaseModel):
    title: str
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    url: Optional[str] = None


class ExperienceInput(BaseModel):
    title: str
    company: str
    duration: Optional[str] = None
    description: str = ""
    is_internship: bool = False


class OnboardingRequest(BaseModel):
    full_name: Optional[str] = None
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    university: Optional[str] = None
    graduation_year: Optional[int] = None
    current_status: Optional[str] = None
    experience_years: float = Field(default=0.0, ge=0.0, le=50.0)
    experience_level: str = "Internship"
    skills: list[str] = Field(default_factory=list)
    preferred_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    work_arrangements: list[str] = Field(default_factory=list)
    min_compensation: Optional[float] = Field(default=None, ge=0.0)
    compensation_currency: str = "INR"
    preferred_industries: list[str] = Field(default_factory=list)
    career_interests: list[str] = Field(default_factory=list)
    job_types: list[str] = Field(default_factory=list)
    headline: Optional[str] = None
    summary: Optional[str] = None


class PreferencesUpdateRequest(BaseModel):
    preferred_roles: Optional[list[str]] = None
    preferred_locations: Optional[list[str]] = None
    work_arrangements: Optional[list[str]] = None
    job_types: Optional[list[str]] = None
    min_compensation: Optional[float] = Field(default=None, ge=0.0)
    compensation_currency: Optional[str] = None
    preferred_industries: Optional[list[str]] = None
    career_interests: Optional[list[str]] = None
    excluded_companies: Optional[list[str]] = None
    target_skills_to_develop: Optional[list[str]] = None
    exclude_unpaid: Optional[bool] = None


class PreferencesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    preferred_roles: list[str]
    preferred_locations: list[str]
    work_arrangements: list[str]
    job_types: list[str]
    min_compensation: Optional[float]
    compensation_currency: str
    preferred_industries: list[str]
    career_interests: list[str]
    excluded_companies: list[str]
    target_skills_to_develop: list[str]
    exclude_unpaid: bool
    updated_at: datetime


class CandidateProfileUpdateRequest(BaseModel):
    headline: Optional[str] = None
    summary: Optional[str] = None
    current_status: Optional[str] = None
    experience_years: Optional[float] = Field(default=None, ge=0.0, le=50.0)
    experience_level: Optional[str] = None
    skills: Optional[list[SkillInput]] = None
    education: Optional[list[EducationInput]] = None
    projects: Optional[list[ProjectInput]] = None
    experiences: Optional[list[ExperienceInput]] = None
    achievements: Optional[list[str]] = None
    certifications: Optional[list[str]] = None
    relevant_coursework: Optional[list[str]] = None


class CandidateProfileResponse(BaseModel):
    id: str
    user_id: str
    full_name: str
    headline: Optional[str]
    summary: Optional[str]
    current_status: Optional[str]
    experience_years: float
    experience_level: str
    skills: list[SkillInput]
    education: list[EducationInput]
    projects: list[ProjectInput]
    experiences: list[ExperienceInput]
    achievements: list[str]
    certifications: list[str]
    relevant_coursework: list[str]
    missing_information: list[str]
    extraction_confidence: Optional[float]
    completion_percentage: int
