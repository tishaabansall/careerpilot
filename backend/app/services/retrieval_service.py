"""Hybrid job retrieval engine: dense vector search + sparse BM25/FTS + Reciprocal Rank Fusion + reranking."""

import re
from datetime import datetime, timedelta, timezone

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.logging import LatencyTimer, get_logger
from app.models.job import Job
from app.schemas.job import JobSearchFilters, RetrievalMetadata
from app.services.embedding_service import embedding_service
from app.services.taxonomy import normalize_location, normalize_skill

logger = get_logger(__name__)


def _apply_sql_filters(stmt: object, filters: JobSearchFilters) -> object:
    if filters.title:
        stmt = stmt.where(Job.normalized_title.contains(filters.title.lower().strip()))  # type: ignore[attr-defined]
    if filters.company:
        stmt = stmt.where(Job.company.ilike(f"%{filters.company.strip()}%"))  # type: ignore[attr-defined]
    if filters.location:
        norm_loc = normalize_location(filters.location)
        stmt = stmt.where(
            (Job.normalized_location.contains(norm_loc)) | (Job.work_mode == "Remote")  # type: ignore[attr-defined]
        )
    if filters.job_type:
        stmt = stmt.where(Job.job_type.ilike(filters.job_type.strip()))  # type: ignore[attr-defined]
    if filters.experience_level:
        stmt = stmt.where(Job.experience_level.ilike(f"%{filters.experience_level.strip()}%"))  # type: ignore[attr-defined]
    if filters.work_mode:
        stmt = stmt.where(Job.work_mode.ilike(filters.work_mode.strip()))  # type: ignore[attr-defined]
    if filters.industry:
        stmt = stmt.where(Job.industry.ilike(f"%{filters.industry.strip()}%"))  # type: ignore[attr-defined]
    if filters.exclude_unpaid:
        stmt = stmt.where(Job.is_unpaid.is_(False))  # type: ignore[attr-defined]
    if filters.min_compensation is not None and filters.min_compensation > 0:
        stmt = stmt.where(
            (Job.compensation_max >= filters.min_compensation)  # type: ignore[attr-defined]
            | (Job.compensation_min >= filters.min_compensation)
        )
    if filters.posted_within_days is not None and filters.posted_within_days > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=filters.posted_within_days)
        stmt = stmt.where(Job.posted_at >= cutoff)  # type: ignore[attr-defined]
    return stmt


def _tokenize_for_bm25(text_val: str) -> list[str]:
    return re.findall(r"[a-z0-9\+\.#]+", text_val.lower())


class HybridRetrievalService:
    """Performs dense vector search, sparse BM25/FTS retrieval, RRF fusion, and cross-reranking."""

    async def retrieve_candidates(
        self,
        db: AsyncSession,
        query: str,
        filters: JobSearchFilters,
        candidate_pool_size: int = 80,
        rrf_k: int = 60,
    ) -> tuple[list[tuple[Job, RetrievalMetadata]], dict[str, object]]:
        settings = get_settings()
        with LatencyTimer() as total_timer:
            # 1. Load filtered jobs with skills and embeddings
            stmt = (
                select(Job)
                .options(selectinload(Job.skills), selectinload(Job.embedding))
            )
            stmt = _apply_sql_filters(stmt, filters)
            result = await db.execute(stmt)
            jobs = list(result.scalars().all())

            # Optional hard filter by required_skills
            if filters.required_skills:
                wanted = {normalize_skill(s) for s in filters.required_skills if s.strip()}
                jobs = [
                    j
                    for j in jobs
                    if wanted.issubset({sk.normalized_name for sk in j.skills})
                    or len(wanted & {sk.normalized_name for sk in j.skills}) > 0
                ]

            if not jobs:
                return [], {
                    "total_filtered": 0,
                    "dense_provider": embedding_service.active_provider,
                    "sparse_engine": "bm25_okapi",
                    "reranker_enabled": settings.enable_reranker,
                    "latency_ms": total_timer.elapsed_ms,
                }

            effective_query = query.strip() or "software engineering ai machine learning internship"

            # 2. Dense retrieval
            dense_ranks: dict[str, int] = {}
            dense_scores: dict[str, float] = {}

            if settings.is_postgres and not filters.required_skills and len(jobs) > 500:
                # Native pgvector cosine distance query path on PostgreSQL
                q_vec = embedding_service.embed_text(effective_query)
                pg_sql = text(
                    "SELECT job_id, 1 - (vector <=> :qvec) AS sim "
                    "FROM job_embeddings ORDER BY vector <=> :qvec LIMIT :lim"
                )
                pg_rows = (await db.execute(pg_sql, {"qvec": str(q_vec), "lim": candidate_pool_size})).all()
                allowed_ids = {j.id for j in jobs}
                rank_idx = 1
                for row in pg_rows:
                    if row.job_id in allowed_ids:
                        dense_scores[row.job_id] = max(float(row.sim), 0.0)
                        dense_ranks[row.job_id] = rank_idx
                        rank_idx += 1
            else:
                q_vec = np.array(embedding_service.embed_text(effective_query), dtype=np.float32)
                vec_jobs = [j for j in jobs if j.embedding is not None and j.embedding.vector]
                if vec_jobs:
                    matrix = np.array([j.embedding.vector for j in vec_jobs], dtype=np.float32)  # type: ignore[union-attr]
                    sims = matrix @ q_vec
                    order = np.argsort(-sims)
                    for rank_pos, idx in enumerate(order, start=1):
                        jid = vec_jobs[int(idx)].id
                        dense_scores[jid] = round(max(float(sims[int(idx)]), 0.0), 4)
                        dense_ranks[jid] = rank_pos

            # 3. Sparse retrieval (BM25Okapi over title, skills, industry, description)
            corpus_docs: list[list[str]] = []
            for j in jobs:
                skill_text = " ".join(sk.name for sk in j.skills)
                doc_str = f"{j.title} {j.title} {skill_text} {skill_text} {j.industry} {j.job_family} {j.description[:500]}"
                corpus_docs.append(_tokenize_for_bm25(doc_str))

            bm25 = BM25Okapi(corpus_docs)
            q_tokens = _tokenize_for_bm25(effective_query)
            raw_bm25 = bm25.get_scores(q_tokens)
            max_bm25 = float(np.max(raw_bm25)) if len(raw_bm25) > 0 else 0.0
            bm25_order = np.argsort(-raw_bm25)

            sparse_ranks: dict[str, int] = {}
            sparse_scores: dict[str, float] = {}
            for rank_pos, idx in enumerate(bm25_order, start=1):
                jid = jobs[int(idx)].id
                norm_score = (float(raw_bm25[int(idx)]) / max_bm25) if max_bm25 > 0 else 0.0
                sparse_scores[jid] = round(norm_score, 4)
                sparse_ranks[jid] = rank_pos

            # 4. Reciprocal Rank Fusion (RRF)
            rrf_scores: dict[str, float] = {}
            for j in jobs:
                d_rank = dense_ranks.get(j.id, len(jobs) + 1)
                s_rank = sparse_ranks.get(j.id, len(jobs) + 1)
                rrf = (1.0 / (rrf_k + d_rank)) + (1.0 / (rrf_k + s_rank))
                rrf_scores[j.id] = round(rrf, 6)

            jobs_by_id = {j.id: j for j in jobs}
            sorted_ids = sorted(rrf_scores.keys(), key=lambda jid: rrf_scores[jid], reverse=True)
            pool_ids = sorted_ids[:candidate_pool_size]
            pool_jobs = [jobs_by_id[jid] for jid in pool_ids]

            # 5. Reranking
            rerank_scores: dict[str, float] = {}
            if settings.enable_reranker and pool_jobs:
                rerank_docs = [
                    f"{j.title} at {j.company} ({j.location}, {j.work_mode}). "
                    f"Skills: {', '.join(sk.name for sk in j.skills)}. {j.description[:400]}"
                    for j in pool_jobs
                ]
                scores = embedding_service.rerank(effective_query, rerank_docs)
                for j, sc in zip(pool_jobs, scores):
                    rerank_scores[j.id] = sc

                pool_jobs.sort(
                    key=lambda j: (0.65 * rerank_scores.get(j.id, 0.0) + 0.35 * (rrf_scores[j.id] * 30.0)),
                    reverse=True,
                )

            results: list[tuple[Job, RetrievalMetadata]] = []
            for j in pool_jobs:
                meta = RetrievalMetadata(
                    dense_score=dense_scores.get(j.id, 0.0),
                    dense_rank=dense_ranks.get(j.id),
                    sparse_score=sparse_scores.get(j.id, 0.0),
                    sparse_rank=sparse_ranks.get(j.id),
                    rrf_score=rrf_scores.get(j.id, 0.0),
                    rerank_score=rerank_scores.get(j.id),
                    latency_ms=total_timer.elapsed_ms,
                )
                results.append((j, meta))

        stats = {
            "total_filtered": len(jobs),
            "candidate_pool_returned": len(results),
            "dense_provider": embedding_service.active_provider,
            "sparse_engine": "bm25_okapi" + ("+pgvector" if settings.is_postgres else ""),
            "reranker_enabled": settings.enable_reranker,
            "latency_ms": total_timer.elapsed_ms,
        }
        return results, stats


retrieval_service = HybridRetrievalService()
