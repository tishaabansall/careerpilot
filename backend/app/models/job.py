"""Job, skill, embedding, saved job, feedback, and application tracking ORM models."""

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.types import EmbeddingVector
from app.models.user import new_uuid, utcnow


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_title_company", "title", "company"),
        Index("ix_jobs_location_type", "normalized_location", "job_type"),
        Index("ix_jobs_work_mode", "work_mode"),
        Index("ix_jobs_posted_at", "posted_at"),
        Index("ix_jobs_dedup_hash", "dedup_hash", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    external_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    responsibilities: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    required_qualifications: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferred_qualifications: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    experience_level: Mapped[str] = mapped_column(String(64), default="Entry Level", nullable=False, index=True)
    min_experience_years: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_experience_years: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    job_type: Mapped[str] = mapped_column(String(64), default="Full-time", nullable=False)  # Internship | Full-time | Contract
    work_mode: Mapped[str] = mapped_column(String(32), default="Hybrid", nullable=False)  # Remote | Hybrid | Onsite
    location: Mapped[str] = mapped_column(String(255), default="Remote", nullable=False)
    normalized_location: Mapped[str] = mapped_column(String(255), default="remote", nullable=False)

    compensation_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    compensation_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    compensation_currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    compensation_period: Mapped[str] = mapped_column(String(32), default="month", nullable=False)  # month | year
    is_unpaid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    industry: Mapped[str] = mapped_column(String(120), default="Technology", nullable=False, index=True)
    job_family: Mapped[str] = mapped_column(String(120), default="Software Engineering", nullable=False, index=True)
    application_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    source: Mapped[str] = mapped_column(String(120), default="synthetic_benchmark", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    freshness_status: Mapped[str] = mapped_column(
        String(32), default="unverified", nullable=False
    )  # verified_active | unverified | expired | unknown

    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    application_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    dedup_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    skills: Mapped[list["JobSkill"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    embedding: Mapped[Optional["JobEmbedding"]] = relationship(
        back_populates="job", uselist=False, cascade="all, delete-orphan"
    )


class JobSkill(Base):
    __tablename__ = "job_skills"
    __table_args__ = (
        UniqueConstraint("job_id", "normalized_name", "requirement_type", name="uq_job_skill"),
        Index("ix_job_skills_norm", "normalized_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(120), nullable=False)
    requirement_type: Mapped[str] = mapped_column(
        String(32), default="required", nullable=False
    )  # required | preferred
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    job: Mapped["Job"] = relationship(back_populates="skills")


class JobEmbedding(Base):
    __tablename__ = "job_embeddings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_text: Mapped[str] = mapped_column(Text, nullable=False)
    vector: Mapped[list[float]] = mapped_column(EmbeddingVector(384), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    job: Mapped["Job"] = relationship(back_populates="embedding")


class SavedJob(Base):
    __tablename__ = "saved_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_saved_job_user_job"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class JobFeedback(Base):
    __tablename__ = "job_feedback"
    __table_args__ = (
        Index("ix_job_feedback_user_job", "user_id", "job_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    feedback_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # relevant | not_relevant | not_interested | already_applied | mismatch_experience | mismatch_location | mismatch_compensation | viewed
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_application_user_job"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="Interested", nullable=False, index=True
    )  # Interested | Saved | Preparing | Applied | OA | Interview | Offer | Rejected | Withdrawn
    applied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    interview_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    follow_up_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    prep_checklist: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    history: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
