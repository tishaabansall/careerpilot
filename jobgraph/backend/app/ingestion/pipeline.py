"""JobGraph incremental ETL & embedding generation pipeline."""

import csv
import hashlib
import io
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.job import IngestionRun, Job, JobEmbedding

settings = get_settings()

SKILL_ALIASES = {
    "py": "Python",
    "python3": "Python",
    "js": "JavaScript",
    "ts": "TypeScript",
    "postgres": "PostgreSQL",
    "pg": "PostgreSQL",
    "ml": "Machine Learning",
    "dl": "Deep Learning",
    "nlp": "NLP",
    "llm": "LLMs",
    "llms": "LLMs",
    "rag": "RAG",
    "fastapi": "FastAPI",
    "reactjs": "React",
    "react.js": "React",
    "nodejs": "Node.js",
    "cpp": "C++",
    "c++": "C++",
    "sql": "SQL",
    "docker": "Docker",
    "k8s": "Kubernetes",
}


def normalize_title(title: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s\+\#]", " ", title.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_skill(skill: str) -> str:
    s = skill.strip()
    if not s:
        return ""
    alias = SKILL_ALIASES.get(s.lower())
    return alias if alias else s


def normalize_skills(skills: Any) -> list[str]:
    if not skills:
        return []
    if isinstance(skills, str):
        items = [x.strip() for x in re.split(r"[,;|]", skills) if x.strip()]
    elif isinstance(skills, list):
        items = [str(x).strip() for x in skills if str(x).strip()]
    else:
        items = []
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        norm = normalize_skill(item)
        if norm and norm.lower() not in seen:
            seen.add(norm.lower())
            out.append(norm)
    return out


def compute_content_hash(record: dict[str, Any]) -> str:
    payload = "|".join([
        str(record.get("title", "")).strip().lower(),
        str(record.get("company", "")).strip().lower(),
        str(record.get("location", "")).strip().lower(),
        str(record.get("description", "")).strip().lower()[:500],
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def generate_embedding(text_input: str, dim: int = 384) -> list[float]:
    """Deterministic normalized hash embedding (or sentence-transformers if configured)."""
    tokens = re.findall(r"[a-z0-9\+\#]+", text_input.lower())
    vec = [0.0] * dim
    if not tokens:
        vec[0] = 1.0
        return vec
    for tok in tokens:
        h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def parse_jsonl_file(path: Path, limit: Optional[int] = None) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
            if limit and len(records) >= limit:
                break
    return records


def parse_csv_bytes(raw: bytes) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    return [dict(row) for row in reader]


async def ingest_records(
    db: AsyncSession,
    records: Iterable[dict[str, Any]],
    source_name: str = "dataset",
    is_synthetic: bool = False,
) -> IngestionRun:
    run = IngestionRun(source=source_name, status="running")
    db.add(run)
    await db.flush()

    processed = inserted = updated = skipped = 0
    now = datetime.now(timezone.utc)

    for raw in records:
        processed += 1
        title = str(raw.get("title") or "").strip()
        company = str(raw.get("company") or "Unknown").strip()
        description = str(raw.get("description") or "").strip()
        if not title or not description:
            skipped += 1
            continue

        location = str(raw.get("location") or "Remote").strip()
        req_skills = normalize_skills(
            raw.get("required_skills") or raw.get("skills") or raw.get("required_qualifications")
        )
        pref_skills = normalize_skills(raw.get("preferred_skills") or raw.get("preferred_qualifications"))
        content_hash = compute_content_hash({
            "title": title,
            "company": company,
            "location": location,
            "description": description,
        })

        existing_res = await db.execute(select(Job).where(Job.content_hash == content_hash))
        existing = existing_res.scalar_one_or_none()

        expires_at = None
        if raw.get("expires_at") or raw.get("application_deadline"):
            exp_raw = raw.get("expires_at") or raw.get("application_deadline")
            try:
                expires_at = datetime.fromisoformat(str(exp_raw).replace("Z", "+00:00"))
            except ValueError:
                expires_at = None

        status = str(raw.get("status") or "active").lower()
        if expires_at and expires_at < now:
            status = "expired"

        comp_min = raw.get("compensation_min")
        comp_max = raw.get("compensation_max")
        is_unpaid = bool(raw.get("is_unpaid", False)) or (comp_min == 0 and comp_max == 0)

        embed_text = f"{title} {company} {location} {' '.join(req_skills)} {description[:400]}"
        vec = generate_embedding(embed_text, dim=settings.embedding_dim)

        if existing is None:
            job = Job(
                id=str(raw.get("id") or raw.get("job_id") or "") or None,
                external_id=str(raw.get("external_id") or raw.get("id") or "") or None,
                title=title,
                normalized_title=normalize_title(title),
                company=company,
                location=location,
                normalized_location=location.lower(),
                description=description,
                responsibilities=list(raw.get("responsibilities") or []),
                required_skills=req_skills,
                preferred_skills=pref_skills,
                experience_level=str(raw.get("experience_level") or "Entry"),
                min_experience_years=float(raw.get("min_experience_years") or 0.0),
                max_experience_years=raw.get("max_experience_years"),
                employment_type=str(raw.get("employment_type") or raw.get("job_type") or "Internship"),
                work_mode=str(raw.get("work_mode") or "Hybrid"),
                compensation_min=float(comp_min) if comp_min is not None else None,
                compensation_max=float(comp_max) if comp_max is not None else None,
                compensation_currency=str(raw.get("compensation_currency") or "INR"),
                compensation_period=str(raw.get("compensation_period") or "month"),
                is_unpaid=is_unpaid,
                application_url=raw.get("application_url"),
                source=str(raw.get("source") or source_name),
                is_synthetic=bool(raw.get("is_synthetic", is_synthetic)),
                status=status,
                expires_at=expires_at,
                content_hash=content_hash,
                embedding_version="v1",
            )
            db.add(job)
            await db.flush()
            db.add(
                JobEmbedding(
                    job_id=job.id,
                    model_name=settings.embedding_model_name,
                    embedding_version="v1",
                    vector=vec,
                )
            )
            inserted += 1
        else:
            if existing.status != status or existing.required_skills != req_skills:
                existing.status = status
                existing.required_skills = req_skills
                existing.preferred_skills = pref_skills
                updated += 1
            else:
                skipped += 1

    run.status = "completed"
    run.records_processed = processed
    run.records_inserted = inserted
    run.records_updated = updated
    run.records_skipped = skipped
    run.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(run)
    return run
