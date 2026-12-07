"""JobGraph 4-mode search engine: keyword (BM25), semantic (vector), hybrid (RRF), hybrid_reranked."""

import re
import time

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.job import JGJob
from app.schemas.search import JGJobResult, RetrievalMetadata, SearchFilters, SearchRequest, SearchResponse
from app.services.ingestion import embed_texts_local, normalize_location, normalize_skill


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9\+\.#]+", text.lower())


def _apply_filters(stmt: object, filters: SearchFilters) -> object:
    if not filters.include_expired:
        stmt = stmt.where(JGJob.status == "active")  # type: ignore[attr-defined]
    if filters.employment_type:
        low_types = [t.lower() for t in filters.employment_type]
        stmt = stmt.where(JGJob.employment_type.in_([t.title() if t != "full-time" else "Full-time" for t in low_types]))  # type: ignore[attr-defined]
    if filters.work_modes:
        stmt = stmt.where(JGJob.work_mode.in_([m.title() for m in filters.work_modes]))  # type: ignore[attr-defined]
    if filters.experience_level:
        stmt = stmt.where(JGJob.experience_level.ilike(f"%{filters.experience_level}%"))  # type: ignore[attr-defined]
    if filters.min_stipend is not None and filters.min_stipend > 0:
        stmt = stmt.where((JGJob.compensation_max >= filters.min_stipend) | (JGJob.compensation_min >= filters.min_stipend))  # type: ignore[attr-defined]
    if filters.exclude_unpaid:
        stmt = stmt.where(JGJob.is_unpaid.is_(False))  # type: ignore[attr-defined]
    if filters.industry:
        stmt = stmt.where(JGJob.industry.ilike(f"%{filters.industry}%"))  # type: ignore[attr-defined]
    if filters.company:
        stmt = stmt.where(JGJob.company.ilike(f"%{filters.company}%"))  # type: ignore[attr-defined]
    return stmt


def _serialize_job(job: JGJob, meta: RetrievalMetadata) -> JGJobResult:
    return JGJobResult(
        job_id=job.id,
        title=job.title,
        company=job.company,
        company_description=job.company_description,
        location=job.location,
        work_mode=job.work_mode,
        employment_type=job.employment_type,
        experience_level=job.experience_level,
        min_experience_years=job.min_experience_years,
        max_experience_years=job.max_experience_years,
        compensation_min=job.compensation_min,
        compensation_max=job.compensation_max,
        compensation_currency=job.compensation_currency,
        compensation_period=job.compensation_period,
        is_unpaid=job.is_unpaid,
        industry=job.industry,
        job_family=job.job_family,
        required_skills=[s.name for s in job.skills if s.requirement_type == "required"],
        preferred_skills=[s.name for s in job.skills if s.requirement_type == "preferred"],
        responsibilities=job.responsibilities or [],
        job_description=job.description,
        application_url=job.application_url,
        source=job.source,
        is_synthetic=job.is_synthetic,
        status=job.status,
        posted_at=job.posted_at,
        expires_at=job.expires_at,
        retrieval_metadata=meta,
    )


class JobGraphSearchEngine:
    async def search(self, db: AsyncSession, req: SearchRequest) -> SearchResponse:
        t0 = time.perf_counter()
        stmt = select(JGJob).options(selectinload(JGJob.skills), selectinload(JGJob.embedding))
        stmt = _apply_filters(stmt, req.filters)
        jobs = list((await db.execute(stmt)).scalars().all())

        if req.filters.locations:
            wanted_locs = {normalize_location(l) for l in req.filters.locations if l.strip()}
            jobs = [
                j
                for j in jobs
                if any(wl in j.normalized_location or j.normalized_location in wl for wl in wanted_locs)
                or (j.work_mode == "Remote" and "remote" in wanted_locs)
            ]

        if req.filters.required_skills:
            wanted_sk = {normalize_skill(s) for s in req.filters.required_skills if s.strip()}
            jobs = [
                j
                for j in jobs
                if len(wanted_sk & {s.normalized_name for s in j.skills}) > 0
            ]

        if not jobs:
            return SearchResponse(
                query=req.query,
                retrieval_method=req.retrieval_method,
                total_results=0,
                page=req.page,
                page_size=req.page_size,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                results=[],
            )

        query_text = req.query.strip() or "software engineering internship"
        method = req.retrieval_method

        # Keyword (BM25)
        kw_scores: dict[str, float] = {}
        kw_ranks: dict[str, int] = {}
        if method in {"keyword", "hybrid", "hybrid_reranked"}:
            corpus = [
                _tokenize(f"{j.title} {j.title} {' '.join(s.name for s in j.skills)} {j.industry} {j.description[:500]}")
                for j in jobs
            ]
            bm25 = BM25Okapi(corpus)
            raw_bm25 = bm25.get_scores(_tokenize(query_text))
            max_b = float(np.max(raw_bm25)) if len(raw_bm25) else 0.0
            for rank_pos, idx in enumerate(np.argsort(-raw_bm25), start=1):
                jid = jobs[int(idx)].id
                kw_scores[jid] = round((float(raw_bm25[int(idx)]) / max_b) if max_b > 0 else 0.0, 4)
                kw_ranks[jid] = rank_pos

        # Semantic (Vector cosine)
        sem_scores: dict[str, float] = {}
        sem_ranks: dict[str, int] = {}
        if method in {"semantic", "hybrid", "hybrid_reranked"}:
            q_vec = np.array(embed_texts_local([query_text])[0], dtype=np.float32)
            vec_jobs = [j for j in jobs if j.embedding is not None and j.embedding.vector]
            if vec_jobs:
                mat = np.array([j.embedding.vector for j in vec_jobs], dtype=np.float32)  # type: ignore[union-attr]
                sims = mat @ q_vec
                for rank_pos, idx in enumerate(np.argsort(-sims), start=1):
                    jid = vec_jobs[int(idx)].id
                    sem_scores[jid] = round(max(float(sims[int(idx)]), 0.0), 4)
                    sem_ranks[jid] = rank_pos

        # Fusion / Ordering
        jobs_by_id = {j.id: j for j in jobs}
        rrf_scores: dict[str, float] = {}
        rerank_scores: dict[str, float] = {}

        if method == "keyword":
            ordered_ids = sorted(jobs_by_id.keys(), key=lambda jid: kw_ranks.get(jid, 999999))
        elif method == "semantic":
            ordered_ids = sorted(jobs_by_id.keys(), key=lambda jid: sem_ranks.get(jid, 999999))
        else:
            k = 60
            for jid in jobs_by_id:
                rrf_scores[jid] = round(
                    (1.0 / (k + kw_ranks.get(jid, len(jobs) + 1)))
                    + (1.0 / (k + sem_ranks.get(jid, len(jobs) + 1))),
                    6,
                )
            ordered_ids = sorted(jobs_by_id.keys(), key=lambda jid: rrf_scores[jid], reverse=True)

        pool_ids = ordered_ids[: max(req.top_k, req.page * req.page_size)]

        if method == "hybrid_reranked" and pool_ids:
            q_toks = set(_tokenize(query_text))
            for jid in pool_ids:
                j = jobs_by_id[jid]
                doc_toks = set(_tokenize(f"{j.title} {' '.join(s.name for s in j.skills)} {j.description[:300]}"))
                overlap = len(q_toks & doc_toks) / max(len(q_toks), 1)
                rerank_scores[jid] = round(0.6 * sem_scores.get(jid, 0.0) + 0.4 * min(overlap * 1.4, 1.0), 4)
            pool_ids.sort(key=lambda jid: (0.65 * rerank_scores[jid] + 0.35 * rrf_scores.get(jid, 0.0) * 30.0), reverse=True)

        start = (req.page - 1) * req.page_size
        page_ids = pool_ids[start : start + req.page_size]
        results = [
            _serialize_job(
                jobs_by_id[jid],
                RetrievalMetadata(
                    keyword_rank=kw_ranks.get(jid),
                    keyword_score=kw_scores.get(jid, 0.0),
                    semantic_rank=sem_ranks.get(jid),
                    semantic_score=sem_scores.get(jid, 0.0),
                    rrf_score=rrf_scores.get(jid, 0.0),
                    reranker_score=rerank_scores.get(jid),
                ),
            )
            for jid in page_ids
        ]

        return SearchResponse(
            query=req.query,
            retrieval_method=method,
            total_results=len(pool_ids),
            page=req.page,
            page_size=req.page_size,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            results=results,
        )


search_engine = JobGraphSearchEngine()
