"""JobGraph incremental ETL ingestion, normalization, deduplication, and expiration handling."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any, Iterable, Optional

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import JGIngestionRun, JGJob, JGJobEmbedding, JGJobSkill


def normalize_skill(skill: str) -> str:
    aliases = {
        "py": "python", "python3": "python", "js": "javascript", "ts": "typescript",
        "reactjs": "react", "postgres": "postgresql", "ml": "machine learning",
        "nlp": "natural language processing", "llms": "llm", "genai": "generative ai",
    }
    cleaned = re.sub(r"\s+", " ", skill.strip().lower())
    return aliases.get(cleaned, cleaned)


def normalize_location(loc: str) -> str:
    cleaned = re.sub(r"\s+", " ", loc.strip().lower())
    for k, v in {"bengaluru": "bangalore", "blr": "bangalore", "gurugram": "gurgaon", "new delhi": "delhi"}.items():
        if k in cleaned:
            return v
    return cleaned.split(",")[0].strip()


def infer_job_family(title: str) -> str:
    t = title.lower()
    if any(w in t for w in ["ai", "llm", "nlp", "ml", "machine learning", "generative"]):
        return "Ai Engineering"
    if any(w in t for w in ["data", "analytics"]):
        return "Data Science"
    if any(w in t for w in ["backend", "api"]):
        return "Backend Engineering"
    if any(w in t for w in ["frontend", "react"]):
        return "Frontend Engineering"
    if any(w in t for w in ["full stack", "fullstack"]):
        return "Full Stack Engineering"
    if any(w in t for w in ["devops", "sre", "cloud"]):
        return "Devops & Cloud"
    return "Software Engineering"


def embed_texts_local(texts: list[str], dim: int = 384) -> list[list[float]]:
    """Deterministic L2-normalized semantic-cluster projection embeddings."""
    expansions = {
        "ai": ["artificial_intelligence", "ml", "llm", "nlp"],
        "llm": ["large_language_model", "generative_ai", "rag", "langchain", "nlp"],
        "rag": ["retrieval_augmented_generation", "vector_database", "embeddings", "llm"],
        "nlp": ["natural_language_processing", "llm", "embeddings", "transformers"],
        "fastapi": ["python", "backend", "api", "rest"],
        "backend": ["api", "server", "database", "python", "fastapi", "sql"],
        "react": ["frontend", "typescript", "javascript", "ui"],
    }
    vectors: list[list[float]] = []
    for text in texts:
        vec = np.zeros(dim, dtype=np.float32)
        tokens = re.findall(r"[a-z0-9\+\.#]+", text.lower())
        expanded = list(tokens)
        for tok in tokens:
            expanded.extend(expansions.get(tok, []))
        if not expanded:
            vec[0] = 1.0
        else:
            for tok in expanded:
                d = hashlib.blake2b(tok.encode("utf-8"), digest_size=12).digest()
                b1 = int.from_bytes(d[:4], "little") % dim
                b2 = int.from_bytes(d[4:8], "little") % dim
                s1 = 1.0 if (d[8] & 1) == 0 else -1.0
                s2 = 1.0 if (d[9] & 1) == 0 else -1.0
                vec[b1] += s1
                vec[b2] += s2 * 0.5
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec /= norm
        vectors.append([round(float(x), 6) for x in vec])
    return vectors


def _build_dedup_hash(company: str, title: str, location: str, ext_id: Optional[str], desc: str) -> str:
    nc = re.sub(r"[^a-z0-9]", "", company.lower())
    nt = re.sub(r"[^a-z0-9]", "", title.lower())
    nl = normalize_location(location)
    sig = ext_id or hashlib.sha256(desc[:300].lower().encode()).hexdigest()[:16]
    return hashlib.sha256(f"{nc}|{nt}|{nl}|{sig}".encode()).hexdigest()


async def ingest_records(
    db: AsyncSession,
    records: Iterable[dict[str, Any]],
    source: str = "jsonl_import",
    mark_expired: bool = True,
    batch_size: int = 500,
) -> JGIngestionRun:
    t0 = time.perf_counter()
    rec_list = list(records)
    inserted = updated = skipped = expired_marked = 0
    pending_emb: list[tuple[JGJob, str, str]] = []
    now = datetime.now(timezone.utc)

    for idx in range(0, len(rec_list), batch_size):
        chunk = rec_list[idx : idx + batch_size]
        hashes = [
            _build_dedup_hash(
                r.get("company", ""),
                r.get("title", ""),
                r.get("location", "Remote"),
                r.get("external_id"),
                r.get("description", ""),
            )
            for r in chunk
        ]
        existing_res = await db.execute(select(JGJob).where(JGJob.dedup_hash.in_(hashes)))
        existing_map = {j.dedup_hash: j for j in existing_res.scalars().all()}
        seen: set[str] = set()

        for r, d_hash in zip(chunk, hashes):
            if d_hash in seen:
                skipped += 1
                continue
            seen.add(d_hash)

            title = str(r.get("title", "")).strip()
            desc = re.sub(r"\s+", " ", str(r.get("description", "")).strip())
            if not title or len(desc) < 10:
                skipped += 1
                continue

            req_skills = [str(s).strip() for s in r.get("required_skills", []) if str(s).strip()]
            pref_skills = [str(s).strip() for s in r.get("preferred_skills", []) if str(s).strip()]
            emb_text = f"{title}\n{', '.join(req_skills)}\n{desc[:1000]}"
            c_hash = hashlib.sha256(emb_text.encode()).hexdigest()

            exp_dt = None
            if r.get("application_deadline"):
                try:
                    exp_dt = datetime.fromisoformat(str(r["application_deadline"]))
                except ValueError:
                    exp_dt = None
            posted_dt = now - timedelta(days=idx % 21)
            if r.get("posted_at"):
                try:
                    posted_dt = datetime.fromisoformat(str(r["posted_at"]))
                except ValueError:
                    pass

            status_val = "expired" if (mark_expired and exp_dt and exp_dt.replace(tzinfo=timezone.utc) < now) else "active"

            existing = existing_map.get(d_hash)
            if existing is not None:
                if existing.content_hash == c_hash and existing.status == status_val:
                    skipped += 1
                    continue
                existing.title = title
                existing.normalized_title = title.lower()
                existing.description = desc
                existing.content_hash = c_hash
                existing.status = status_val
                updated += 1
                pending_emb.append((existing, emb_text, c_hash))
                continue

            job = JGJob(
                external_id=r.get("external_id"),
                title=title,
                normalized_title=title.lower(),
                company=str(r.get("company", "Partner")).strip(),
                company_description=r.get("company_description"),
                description=desc,
                responsibilities=r.get("responsibilities", []),
                required_qualifications=r.get("required_qualifications", []),
                preferred_qualifications=r.get("preferred_qualifications", []),
                experience_level=r.get("experience_level") or "Entry Level",
                min_experience_years=float(r.get("min_experience_years") or 0.0),
                max_experience_years=r.get("max_experience_years"),
                employment_type=r.get("job_type") or r.get("employment_type") or "Full-time",
                work_mode=r.get("work_mode") or "Hybrid",
                location=r.get("location") or "Remote",
                normalized_location=normalize_location(r.get("location") or "Remote"),
                compensation_min=r.get("compensation_min"),
                compensation_max=r.get("compensation_max"),
                compensation_currency=r.get("compensation_currency") or "INR",
                compensation_period=r.get("compensation_period") or "month",
                is_unpaid=bool(r.get("is_unpaid", False)),
                industry=r.get("industry") or "Technology",
                job_family=infer_job_family(title),
                application_url=r.get("application_url"),
                source=r.get("source") or source,
                is_synthetic=bool(r.get("is_synthetic", False)),
                status=status_val,
                posted_at=posted_dt,
                expires_at=exp_dt,
                dedup_hash=d_hash,
                content_hash=c_hash,
            )
            db.add(job)
            await db.flush()

            sk_seen: set[tuple[str, str]] = set()
            for sk in req_skills:
                n = normalize_skill(sk)
                if (n, "required") not in sk_seen:
                    sk_seen.add((n, "required"))
                    db.add(JGJobSkill(job_id=job.id, name=sk, normalized_name=n, requirement_type="required"))
            for sk in pref_skills:
                n = normalize_skill(sk)
                if (n, "preferred") not in sk_seen and (n, "required") not in sk_seen:
                    sk_seen.add((n, "preferred"))
                    db.add(JGJobSkill(job_id=job.id, name=sk, normalized_name=n, requirement_type="preferred"))
            inserted += 1
            pending_emb.append((job, emb_text, c_hash))
        await db.commit()

    for idx in range(0, len(pending_emb), batch_size):
        chunk = pending_emb[idx : idx + batch_size]
        vecs = embed_texts_local([c[1] for c in chunk])
        jids = [c[0].id for c in chunk]
        ex_res = await db.execute(select(JGJobEmbedding).where(JGJobEmbedding.job_id.in_(jids)))
        ex_map = {e.job_id: e for e in ex_res.scalars().all()}
        for (job, _, c_hash), vec in zip(chunk, vecs):
            if job.id in ex_map:
                ex_map[job.id].vector = vec
                ex_map[job.id].content_hash = c_hash
            else:
                db.add(JGJobEmbedding(job_id=job.id, content_hash=c_hash, vector=vec))
        await db.commit()

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    run = JGIngestionRun(
        source=source,
        inserted=inserted,
        updated=updated,
        skipped=skipped,
        expired_marked=expired_marked,
        duration_ms=duration_ms,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return run


async def ingest_from_jsonl_file(db: AsyncSession, path: Path, limit: Optional[int] = None) -> JGIngestionRun:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
                if limit and len(records) >= limit:
                    break
    return await ingest_records(db, records, source=str(path.name))
