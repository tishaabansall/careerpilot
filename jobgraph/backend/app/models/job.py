"""Normalized JobGraph ORM models for jobs, skills, embeddings, and ingestion runs."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Job(Base):
    __tablename__ = "jg_jobs"
    __table_args__ = (
        Index("ix_jg_jobs_title_company", "title", "company"),
        Index("ix_jg_jobs_location_type", "normalized_location", "employment_type"),
        Index("ix_jg_jobs_status", "status"),
        Index("ix_jg_jobs_content_hash", "content_hash", unique=True),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    external_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(255), default="Remote", nullable=False)
    normalized_location: Mapped[str] = mapped_column(String(255), default="remote", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    responsibilities: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    required_skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferred_skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    experience_level: Mapped[str] = mapped_column(String(64), default="Entry", nullable=False, index=True)
    min_experience_years: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_experience_years: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    employment_type: Mapped[str] = mapped_column(String(64), default="Internship", nullable=False)
    work_mode: Mapped[str] = mapped_column(String(32), default="Hybrid", nullable=False)

    compensation_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    compensation_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    compensation_currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    compensation_period: Mapped[str] = mapped_column(String(32), default="month", nullable=False)
    is_unpaid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    application_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    source: Mapped[str] = mapped_column(String(120), default="dataset", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)  # active | expired

    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_version: Mapped[str] = mapped_column(String(64), default="v1", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    embedding: Mapped[Optional["JobEmbedding"]] = relationship(
        back_populates="job", uselist=False, cascade="all, delete-orphan"
    )


class JobEmbedding(Base):
    __tablename__ = "jg_job_embeddings"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("jg_jobs.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    embedding_version: Mapped[str] = mapped_column(String(64), default="v1", nullable=False)
    vector: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    job: Mapped["Job"] = relationship(back_populates="embedding")


class IngestionRun(Base):
    __tablename__ = "jg_ingestion_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    records_processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_inserted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
