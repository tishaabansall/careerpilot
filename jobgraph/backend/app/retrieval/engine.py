"""JobGraph 4-stage retrieval engine: Keyword (BM25), Semantic, Hybrid (RRF), and Reranked."""

import math
import re
import time
from collections import Counter
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.ingestion.pipeline import generate_embedding
from app.models.job import Job
from app.schemas.search import JobResultItem, RetrievalMetadata, SearchFilters

settings = get_settings()


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9\+\#]+", text.lower())


def _bm25_score(query_tokens: list[str], doc_tokens: list[str], avg_len: float = 80.0, k1: float = 1.5, b: float = 0.75) -> float:
    if not query_tokens or not doc_tokens:
        return 0.0
    counts = Counter(doc_tokens)
    doc_len = len(doc_tokens)
    score = 0.0
    for qt in set(query_tokens):
        tf = counts.get(qt, 0)
        if tf == 0:
            continue
        denom = tf + k1 * (1 - b + b * (doc_len / max(avg_len, 1.0)))
        score += (tf * (k1 + 1)) / denom
    return round(score, 6)


def _cosine_similarity(v1: list[float], v2: list[float]) -> float:
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    n1 = math.sqrt(sum(a * a for a in v1)) or 1.0
    n2 = math.sqrt(sum(b * b for b in v2)) or 1.0
    return round(dot / (n1 * n2), 6)


def _cross_encoder_score(query: str, job: Job) -> float:
    """Lightweight lexical + skill + title alignment reranker."""
    q_tokens = set(_tokenize(query))
    if not q_tokens:
        return 0.0
    title_tokens = set(_tokenize(job.title))
    skill_tokens = set(_tokenize(" ".join(job.required_skills)))
    desc_tokens = set(_tokenize(job.description[:600]))

    title_overlap = len(q_tokens & title_tokens) / len(q_tokens)
    skill_overlap = len(q_tokens & skill_tokens) / len(q_tokens)
    desc_overlap = len(q_tokens & desc_tokens) / len(q_tokens)
    return round(0.45 * title_overlap + 0.35 * skill_overlap + 0.20 * desc_overlap, 6)


def _passes_filters(job: Job, filters: SearchFilters) -> bool:
    if not filters.include_expired and job.status == "expired":
        return False
    if filters.exclude_unpaid and job.is_unpaid:
        return False
    if filters.min_stipend is not None:
        comp = job.compensation_max or job.compensation_min or 0.0
        if comp < filters.min_stipend:
            return False
    if filters.locations:
        loc_lower = job.normalized_location
        if not any(loc.lower() in loc_lower for loc in filters.locations):
            return False
    if filters.employment_type:
        emp_lower = job.employment_type.lower()
        if not any(et.lower() in emp_lower for et in filters.employment_type):
            return False
    if filters.work_mode:
        wm_lower = job.work_mode.lower()
        if not any(wm.lower() in wm_lower for wm in filters.work_mode):
            return False
    if filters.experience_level:
        if filters.experience_level.lower() not in job.experience_level.lower():
            return False
    if filters.skills:
        job_skills_lower = {s.lower() for s in job.required_skills}
        if not any(s.lower() in job_skills_lower for s in filters.skills):
            return False
    return True


def _to_result_item(job: Job, meta: RetrievalMetadata) -> JobResultItem:
    return JobResultItem(
        job_id=job.id,
        title=job.title,
        company=job.company,
        location=job.location,
        employment_type=job.employment_type,
        work_mode=job.work_mode,
        experience_level=job.experience_level,
        compensation_min=job.compensation_min,
        compensation_max=job.compensation_max,
        compensation_currency=job.compensation_currency,
        compensation_period=job.compensation_period,
        is_unpaid=job.is_unpaid,
        required_skills=job.required_skills,
        preferred_skills=job.preferred_skills,
        job_description=job.description,
        responsibilities=job.responsibilities,
        application_url=job.application_url,
        source=job.source,
        is_synthetic=job.is_synthetic,
        status=job.status,
        posted_at=job.posted_at,
        expires_at=job.expires_at,
        retrieval_metadata=meta,
    )


async def search_jobs(
    db: AsyncSession,
    query: str,
    filters: SearchFilters,
    method: Literal["keyword", "semantic", "hybrid", "hybrid_reranked"] = "hybrid_reranked",
    top_k: int = 20,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[JobResultItem], int, float]:
    start = time.perf_counter()

    stmt = select(Job).options(selectinload(Job.embedding))
    all_jobs = (await db.execute(stmt)).scalars().all()
    filtered_jobs = [j for j in all_jobs if _passes_filters(j, filters)]

    q_tokens = _tokenize(query)
    q_vec = generate_embedding(query, dim=settings.embedding_dim)

    # Compute keyword scores
    kw_scored: list[tuple[Job, float]] = []
    sem_scored: list[tuple[Job, float]] = []

    for job in filtered_jobs:
        doc_tokens = _tokenize(f"{job.title} {' '.join(job.required_skills)} {job.description[:600]}")
        bm25 = _bm25_score(q_tokens, doc_tokens)
        kw_scored.append((job, bm25))

        vec = job.embedding.vector if job.embedding else generate_embedding(
            f"{job.title} {' '.join(job.required_skills)} {job.description[:400]}", dim=settings.embedding_dim
        )
        sem = _cosine_similarity(q_vec, vec)
        sem_scored.append((job, sem))

    kw_scored.sort(key=lambda x: x[1], reverse=True)
    sem_scored.sort(key=lambda x: x[1], reverse=True)

    kw_ranks = {job.id: (idx + 1, score) for idx, (job, score) in enumerate(kw_scored)}
    sem_ranks = {job.id: (idx + 1, score) for idx, (job, score) in enumerate(sem_scored)}

    ranked: list[tuple[Job, RetrievalMetadata, float]] = []
    rrf_k = 60

    for job in filtered_jobs:
        kr, ks = kw_ranks[job.id]
        sr, ss = sem_ranks[job.id]
        rrf = round((1.0 / (rrf_k + kr)) + (1.0 / (rrf_k + sr)), 6)
        rerank = _cross_encoder_score(query, job) if method == "hybrid_reranked" else None

        if method == "keyword":
            final_score = ks
        elif method == "semantic":
            final_score = ss
        elif method == "hybrid":
            final_score = rrf
        else:
            final_score = round(0.6 * (rerank or 0.0) + 0.4 * (rrf * 30.0), 6)

        meta = RetrievalMetadata(
            keyword_rank=kr,
            semantic_rank=sr,
            bm25_score=ks,
            semantic_score=ss,
            rrf_score=rrf,
            reranker_score=rerank,
        )
        ranked.append((job, meta, final_score))

    ranked.sort(key=lambda x: x[2], reverse=True)
    top_ranked = ranked[:top_k]
    total = len(top_ranked)

    offset = (page - 1) * page_size
    paged = top_ranked[offset : offset + page_size]
    results = [_to_result_item(job, meta) for job, meta, _ in paged]

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return results, total, latency_ms
