"""Normalized JobGraph ORM models (no user/auth/saved-job tables)."""

from datetime import datetime, timezone
import json
from typing import Any, Optional
import uuid

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class EmbeddingVector(TypeDecorator[list[float]]):
    impl = JSON
    cache_ok = True

    def __init__(self, dim: int = 384) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: Optional[list[float]], dialect: Any) -> Any:
        return [float(x) for x in value] if value is not None else None

    def process_result_value(self, value: Any, dialect: Any) -> Optional[list[float]]:
        if value is None:
            return None
        if isinstance(value, str):
            return [float(x) for x in json.loads(value)]
        return [float(x) for x in value]


class JGJob(Base):
    __tablename__ = "jg_jobs"
    __table_args__ = (
        Index("ix_jg_jobs_dedup_hash", "dedup_hash", unique=True),
        Index("ix_jg_jobs_status", "status"),
        Index("ix_jg_jobs_loc_type", "normalized_location", "employment_type"),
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

    experience_level: Mapped[str] = mapped_column(String(64), default="Entry Level", nullable=False)
    min_experience_years: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_experience_years: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    employment_type: Mapped[str] = mapped_column(String(64), default="Full-time", nullable=False)
    work_mode: Mapped[str] = mapped_column(String(32), default="Hybrid", nullable=False)
    location: Mapped[str] = mapped_column(String(255), default="Remote", nullable=False)
    normalized_location: Mapped[str] = mapped_column(String(255), default="remote", nullable=False)

    compensation_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    compensation_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    compensation_currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    compensation_period: Mapped[str] = mapped_column(String(32), default="month", nullable=False)
    is_unpaid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    industry: Mapped[str] = mapped_column(String(120), default="Technology", nullable=False)
    job_family: Mapped[str] = mapped_column(String(120), default="Software Engineering", nullable=False)
    application_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    source: Mapped[str] = mapped_column(String(120), default="synthetic_benchmark", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)  # active | expired

    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    dedup_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    skills: Mapped[list["JGJobSkill"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    embedding: Mapped[Optional["JGJobEmbedding"]] = relationship(back_populates="job", uselist=False, cascade="all, delete-orphan")


class JGJobSkill(Base):
    __tablename__ = "jg_job_skills"
    __table_args__ = (UniqueConstraint("job_id", "normalized_name", "requirement_type", name="uq_jg_job_skill"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jg_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    requirement_type: Mapped[str] = mapped_column(String(32), default="required", nullable=False)

    job: Mapped["JGJob"] = relationship(back_populates="skills")


class JGJobEmbedding(Base):
    __tablename__ = "jg_job_embeddings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jg_jobs.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    embedding_version: Mapped[str] = mapped_column(String(64), default="v1-384d", nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    vector: Mapped[list[float]] = mapped_column(EmbeddingVector(384), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    job: Mapped["JGJob"] = relationship(back_populates="embedding")


class JGIngestionRun(Base):
    __tablename__ = "jg_ingestion_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    inserted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expired_marked: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class JGSearchEvalRun(Base):
    __tablename__ = "jg_search_eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    metrics_by_method: Mapped[dict] = mapped_column(JSON, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
