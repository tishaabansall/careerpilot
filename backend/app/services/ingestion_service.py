"""Modular job data ingestion, normalization, deduplication, and batch embedding service."""

import csv
import hashlib
import io
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.security import sanitize_untrusted_text
from app.models.job import Job, JobEmbedding, JobSkill
from app.services.embedding_service import embedding_service
from app.services.taxonomy import (
    SKILL_ALIASES,
    SKILL_CATEGORIES,
    infer_job_family,
    normalize_location,
    normalize_skill,
)

logger = get_logger(__name__)

KNOWN_SKILLS = set(SKILL_ALIASES.keys()) | set(SKILL_ALIASES.values()) | set(SKILL_CATEGORIES.keys()) | {
    "pydantic",
    "sqlalchemy",
    "alembic",
    "asyncio",
    "prompt engineering",
    "semantic search",
    "sentence transformers",
    "scikit-learn",
    "mlops",
    "graphql",
    "microservices",
    "linux",
    "spark",
    "airflow",
    "tableau",
    "power bi",
    "java",
    "spring boot",
    "rust",
    "flutter",
    "react native",
}


class RawJobRecord(BaseModel):
    external_id: Optional[str] = None
    title: str = Field(min_length=2, max_length=255)
    company: str = Field(min_length=1, max_length=255)
    company_description: Optional[str] = None
    description: str = Field(min_length=10)
    responsibilities: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    required_qualifications: list[str] = Field(default_factory=list)
    preferred_qualifications: list[str] = Field(default_factory=list)
    experience_level: Optional[str] = None
    min_experience_years: Optional[float] = None
    max_experience_years: Optional[float] = None
    job_type: str = "Full-time"
    work_mode: str = "Hybrid"
    location: str = "Remote"
    compensation_min: Optional[float] = None
    compensation_max: Optional[float] = None
    compensation_currency: str = "INR"
    compensation_period: str = "month"
    is_unpaid: Optional[bool] = None
    industry: str = "Technology"
    application_url: Optional[str] = None
    source: str = "uploaded_dataset"
    is_synthetic: bool = False
    freshness_status: str = "unverified"
    posted_at: Optional[datetime] = None
    application_deadline: Optional[datetime] = None


def clean_text(text: str) -> str:
    text = sanitize_untrusted_text(text, max_length=12000)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_skills_from_text(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    seen: set[str] = set()
    for skill in sorted(KNOWN_SKILLS, key=len, reverse=True):
        pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
        if re.search(pattern, lowered):
            norm = normalize_skill(skill)
            if norm not in seen:
                seen.add(norm)
                found.append(norm)
    return found


def normalize_experience(
    title: str,
    job_type: str,
    exp_level: Optional[str],
    min_yrs: Optional[float],
    max_yrs: Optional[float],
) -> tuple[str, float, Optional[float]]:
    t_lower = title.lower()
    jt_lower = job_type.lower()
    if "intern" in t_lower or "intern" in jt_lower:
        return "Internship", 0.0, max_yrs if max_yrs is not None else 1.0
    if exp_level:
        lvl = exp_level.strip()
    elif min_yrs is not None and min_yrs <= 1:
        lvl = "Entry Level"
    elif min_yrs is not None and min_yrs <= 3:
        lvl = "Junior / Mid"
    elif min_yrs is not None and min_yrs > 3:
        lvl = "Senior"
    else:
        lvl = "Entry Level"

    min_v = float(min_yrs) if min_yrs is not None else (0.0 if lvl in {"Internship", "Entry Level"} else 2.0)
    max_v = float(max_yrs) if max_yrs is not None else None
    return lvl, min_v, max_v


def normalize_work_mode(work_mode: str, location: str) -> str:
    wm = work_mode.strip().lower()
    loc = location.strip().lower()
    if "remote" in wm or loc == "remote":
        return "Remote"
    if "hybrid" in wm:
        return "Hybrid"
    if "onsite" in wm or "on-site" in wm or "in-office" in wm:
        return "Onsite"
    return "Hybrid"


def normalize_job_type(job_type: str, title: str) -> str:
    jt = job_type.strip().lower()
    if "intern" in jt or "intern" in title.lower():
        return "Internship"
    if "contract" in jt or "freelance" in jt:
        return "Contract"
    return "Full-time"


def build_dedup_hash(company: str, title: str, location: str, description: str, external_id: Optional[str]) -> str:
    norm_company = re.sub(r"[^a-z0-9]", "", company.lower())
    norm_title = re.sub(r"[^a-z0-9]", "", title.lower())
    norm_loc = normalize_location(location)
    desc_sig = hashlib.sha256(re.sub(r"\s+", " ", description.lower()[:500]).encode()).hexdigest()[:16]
    key = f"{norm_company}|{norm_title}|{norm_loc}|{external_id or desc_sig}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def build_job_embedding_text(
    title: str,
    responsibilities: list[str],
    required_skills: list[str],
    preferred_skills: list[str],
    experience_level: str,
    industry: str,
    description: str,
) -> str:
    parts = [
        f"Title: {title}",
        f"Experience: {experience_level}",
        f"Industry: {industry}",
        f"Required Skills: {', '.join(required_skills)}",
    ]
    if preferred_skills:
        parts.append(f"Preferred Skills: {', '.join(preferred_skills)}")
    if responsibilities:
        parts.append(f"Responsibilities: {'; '.join(responsibilities[:5])}")
    parts.append(f"Description: {description[:1200]}")
    return "\n".join(parts)


async def ingest_job_records(
    db: AsyncSession,
    records: Iterable[RawJobRecord],
    batch_size: int = 250,
    generate_embeddings: bool = True,
) -> dict[str, int]:
    """Validate, deduplicate, normalize, insert/update jobs, and batch-generate embeddings."""
    inserted = 0
    updated = 0
    skipped = 0
    pending_embedding_jobs: list[tuple[Job, str, str]] = []

    record_list = list(records)
    for idx in range(0, len(record_list), batch_size):
        chunk = record_list[idx : idx + batch_size]
        hashes = [
            build_dedup_hash(r.company, r.title, r.location, r.description, r.external_id)
            for r in chunk
        ]
        existing_res = await db.execute(select(Job).where(Job.dedup_hash.in_(hashes)))
        existing_by_hash = {j.dedup_hash: j for j in existing_res.scalars().all()}

        seen_in_chunk: set[str] = set()
        for raw, d_hash in zip(chunk, hashes):
            if d_hash in seen_in_chunk:
                skipped += 1
                continue
            seen_in_chunk.add(d_hash)

            cleaned_desc = clean_text(raw.description)
            if len(cleaned_desc) < 10:
                skipped += 1
                continue

            job_type = normalize_job_type(raw.job_type, raw.title)
            work_mode = normalize_work_mode(raw.work_mode, raw.location)
            exp_level, min_exp, max_exp = normalize_experience(
                raw.title,
                job_type,
                raw.experience_level,
                raw.min_experience_years,
                raw.max_experience_years,
            )
            norm_loc = normalize_location(raw.location)
            job_family = infer_job_family(raw.title)

            req_skills = [s.strip() for s in raw.required_skills if s.strip()]
            if not req_skills:
                req_skills = extract_skills_from_text(f"{raw.title} {cleaned_desc}")[:8]
            pref_skills = [s.strip() for s in raw.preferred_skills if s.strip()]

            comp_min = raw.compensation_min
            comp_max = raw.compensation_max
            is_unpaid = bool(raw.is_unpaid) if raw.is_unpaid is not None else (comp_min == 0 and comp_max == 0)

            posted_at = raw.posted_at or (datetime.now(timezone.utc) - timedelta(days=idx % 21))
            emb_text = build_job_embedding_text(
                raw.title,
                raw.responsibilities,
                req_skills,
                pref_skills,
                exp_level,
                raw.industry,
                cleaned_desc,
            )
            content_hash = hashlib.sha256(emb_text.encode("utf-8")).hexdigest()

            existing = existing_by_hash.get(d_hash)
            if existing is not None:
                # Incremental update check
                if existing.description == cleaned_desc and existing.title == raw.title.strip():
                    skipped += 1
                    continue
                existing.title = raw.title.strip()
                existing.normalized_title = raw.title.strip().lower()
                existing.description = cleaned_desc
                existing.responsibilities = raw.responsibilities
                existing.compensation_min = comp_min
                existing.compensation_max = comp_max
                existing.updated_at = datetime.now(timezone.utc)
                updated += 1
                pending_embedding_jobs.append((existing, emb_text, content_hash))
                continue

            job = Job(
                external_id=raw.external_id,
                title=raw.title.strip(),
                normalized_title=raw.title.strip().lower(),
                company=raw.company.strip(),
                company_description=raw.company_description,
                description=cleaned_desc,
                responsibilities=raw.responsibilities,
                required_qualifications=raw.required_qualifications,
                preferred_qualifications=raw.preferred_qualifications,
                experience_level=exp_level,
                min_experience_years=min_exp,
                max_experience_years=max_exp,
                job_type=job_type,
                work_mode=work_mode,
                location=raw.location.strip(),
                normalized_location=norm_loc,
                compensation_min=comp_min,
                compensation_max=comp_max,
                compensation_currency=raw.compensation_currency.upper(),
                compensation_period=raw.compensation_period,
                is_unpaid=is_unpaid,
                industry=raw.industry.strip(),
                job_family=job_family,
                application_url=raw.application_url,
                source=raw.source,
                is_synthetic=raw.is_synthetic,
                freshness_status=raw.freshness_status,
                posted_at=posted_at,
                application_deadline=raw.application_deadline,
                dedup_hash=d_hash,
            )
            db.add(job)
            await db.flush()

            seen_skills: set[tuple[str, str]] = set()
            for skill_name in req_skills:
                norm = normalize_skill(skill_name)
                if (norm, "required") not in seen_skills:
                    seen_skills.add((norm, "required"))
                    db.add(
                        JobSkill(
                            job_id=job.id,
                            name=skill_name,
                            normalized_name=norm,
                            requirement_type="required",
                            weight=1.0,
                        )
                    )
            for skill_name in pref_skills:
                norm = normalize_skill(skill_name)
                if (norm, "preferred") not in seen_skills and (norm, "required") not in seen_skills:
                    seen_skills.add((norm, "preferred"))
                    db.add(
                        JobSkill(
                            job_id=job.id,
                            name=skill_name,
                            normalized_name=norm,
                            requirement_type="preferred",
                            weight=0.6,
                        )
                    )

            inserted += 1
            pending_embedding_jobs.append((job, emb_text, content_hash))

        await db.commit()

    embeddings_created = 0
    if generate_embeddings and pending_embedding_jobs:
        for idx in range(0, len(pending_embedding_jobs), batch_size):
            emb_chunk = pending_embedding_jobs[idx : idx + batch_size]
            texts = [item[1] for item in emb_chunk]
            vectors = embedding_service.embed_batch(texts)
            job_ids = [item[0].id for item in emb_chunk]
            existing_emb_res = await db.execute(
                select(JobEmbedding).where(JobEmbedding.job_id.in_(job_ids))
            )
            existing_emb_map = {e.job_id: e for e in existing_emb_res.scalars().all()}

            for (job, emb_text, content_hash), vec in zip(emb_chunk, vectors):
                existing_emb = existing_emb_map.get(job.id)
                if existing_emb is not None:
                    if existing_emb.content_hash != content_hash:
                        existing_emb.vector = vec
                        existing_emb.embedding_text = emb_text
                        existing_emb.content_hash = content_hash
                        existing_emb.model_name = embedding_service.active_provider
                        embeddings_created += 1
                else:
                    db.add(
                        JobEmbedding(
                            job_id=job.id,
                            model_name=embedding_service.active_provider,
                            content_hash=content_hash,
                            embedding_text=emb_text,
                            vector=vec,
                        )
                    )
                    embeddings_created += 1
            await db.commit()

    logger.info(
        "job_ingestion_complete",
        inserted=inserted,
        updated=updated,
        skipped=skipped,
        embeddings_created=embeddings_created,
    )
    return {
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "embeddings_created": embeddings_created,
    }


def parse_jobs_json_bytes(content: bytes, source: str = "json_upload") -> list[RawJobRecord]:
    payload = json.loads(content.decode("utf-8"))
    items = payload if isinstance(payload, list) else payload.get("jobs", [])
    records: list[RawJobRecord] = []
    for item in items:
        item.setdefault("source", source)
        records.append(RawJobRecord(**item))
    return records


def parse_jobs_csv_bytes(content: bytes, source: str = "csv_upload") -> list[RawJobRecord]:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    records: list[RawJobRecord] = []
    for row in reader:
        req = [s.strip() for s in (row.get("required_skills") or "").split(",") if s.strip()]
        pref = [s.strip() for s in (row.get("preferred_skills") or "").split(",") if s.strip()]
        resp = [s.strip() for s in (row.get("responsibilities") or "").split("|") if s.strip()]
        records.append(
            RawJobRecord(
                external_id=row.get("external_id") or None,
                title=row.get("title", "Software Engineer"),
                company=row.get("company", "Partner Organization"),
                description=row.get("description", "Software engineering opportunity."),
                responsibilities=resp,
                required_skills=req,
                preferred_skills=pref,
                experience_level=row.get("experience_level") or None,
                min_experience_years=float(row["min_experience_years"]) if row.get("min_experience_years") else None,
                job_type=row.get("job_type") or "Full-time",
                work_mode=row.get("work_mode") or "Hybrid",
                location=row.get("location") or "Remote",
                compensation_min=float(row["compensation_min"]) if row.get("compensation_min") else None,
                compensation_max=float(row["compensation_max"]) if row.get("compensation_max") else None,
                compensation_currency=row.get("compensation_currency") or "INR",
                compensation_period=row.get("compensation_period") or "month",
                industry=row.get("industry") or "Technology",
                source=source,
                is_synthetic=str(row.get("is_synthetic", "false")).lower() == "true",
            )
        )
    return records
