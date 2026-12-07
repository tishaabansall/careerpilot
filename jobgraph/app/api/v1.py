"""JobGraph API v1 endpoints."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import verify_service_api_key
from app.database.session import get_db
from app.models.job import JGIngestionRun, JGJob, JGJobEmbedding, JGSearchEvalRun
from app.schemas.search import (
    CompareMethodsRequest,
    IngestionRunRequest,
    JGJobResult,
    RetrievalMetadata,
    SearchRequest,
    SearchResponse,
)
from app.services.evaluation import run_search_evaluation
from app.services.ingestion import ingest_from_jsonl_file
from app.services.search_engine import _serialize_job, search_engine

router = APIRouter(prefix="/api/v1", dependencies=[Depends(verify_service_api_key)], tags=["JobGraph v1"])


@router.post("/search/keyword", response_model=SearchResponse)
async def search_keyword(req: SearchRequest, db: AsyncSession = Depends(get_db)) -> SearchResponse:
    return await search_engine.search(db, req.model_copy(update={"retrieval_method": "keyword"}))


@router.post("/search/semantic", response_model=SearchResponse)
async def search_semantic(req: SearchRequest, db: AsyncSession = Depends(get_db)) -> SearchResponse:
    return await search_engine.search(db, req.model_copy(update={"retrieval_method": "semantic"}))


@router.post("/search/hybrid", response_model=SearchResponse)
async def search_hybrid(req: SearchRequest, db: AsyncSession = Depends(get_db)) -> SearchResponse:
    return await search_engine.search(db, req.model_copy(update={"retrieval_method": "hybrid"}))


@router.post("/search/reranked", response_model=SearchResponse)
async def search_reranked(req: SearchRequest, db: AsyncSession = Depends(get_db)) -> SearchResponse:
    return await search_engine.search(db, req.model_copy(update={"retrieval_method": "hybrid_reranked"}))


@router.post("/search/compare")
async def compare_search_methods(req: CompareMethodsRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    out = {}
    for method in ["keyword", "semantic", "hybrid", "hybrid_reranked"]:
        resp = await search_engine.search(
            db,
            SearchRequest(
                query=req.query,
                filters=req.filters,
                retrieval_method=method,  # type: ignore[arg-type]
                top_k=req.top_k,
                page_size=req.top_k,
            ),
        )
        out[method] = {"latency_ms": resp.latency_ms, "total_results": resp.total_results, "results": resp.results}
    return out


@router.get("/jobs", response_model=dict)
async def list_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict:
    total = int((await db.execute(select(func.count(JGJob.id)).where(JGJob.status == "active"))).scalar() or 0)
    rows = (
        await db.execute(
            select(JGJob)
            .options(selectinload(JGJob.skills))
            .where(JGJob.status == "active")
            .order_by(JGJob.posted_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_job(j, RetrievalMetadata()) for j in rows],
    }


@router.get("/jobs/{job_id}", response_model=JGJobResult)
async def get_job(job_id: str, db: AsyncSession = Depends(get_db)) -> JGJobResult:
    res = await db.execute(select(JGJob).options(selectinload(JGJob.skills)).where(JGJob.id == job_id))
    job = res.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found in JobGraph.")
    return _serialize_job(job, RetrievalMetadata())


@router.get("/index/stats")
async def index_stats(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    total_jobs = int((await db.execute(select(func.count(JGJob.id)))).scalar() or 0)
    active_jobs = int((await db.execute(select(func.count(JGJob.id)).where(JGJob.status == "active"))).scalar() or 0)
    total_embs = int((await db.execute(select(func.count(JGJobEmbedding.id)))).scalar() or 0)
    return {
        "total_jobs": total_jobs,
        "active_jobs": active_jobs,
        "expired_jobs": total_jobs - active_jobs,
        "total_embeddings": total_embs,
    }


@router.get("/index/health")
async def index_health(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    await db.execute(select(func.count(JGJob.id)))
    return {"status": "healthy", "service": "jobgraph"}


@router.post("/ingestion/run")
async def run_ingestion(req: IngestionRunRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    p = Path(req.source)
    if not p.is_absolute():
        p = Path(__file__).resolve().parents[3] / req.source
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"Dataset file not found: {p}")
    run = await ingest_from_jsonl_file(db, p, limit=req.limit)
    return {
        "run_id": run.id,
        "source": run.source,
        "inserted": run.inserted,
        "updated": run.updated,
        "skipped": run.skipped,
        "duration_ms": run.duration_ms,
    }


@router.get("/ingestion/status")
async def ingestion_status(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    res = await db.execute(select(JGIngestionRun).order_by(JGIngestionRun.created_at.desc()).limit(10))
    return [
        {
            "id": r.id,
            "source": r.source,
            "inserted": r.inserted,
            "updated": r.updated,
            "skipped": r.skipped,
            "duration_ms": r.duration_ms,
            "created_at": r.created_at.isoformat(),
        }
        for r in res.scalars().all()
    ]


@router.post("/evaluation/run")
async def trigger_eval(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    run = await run_search_evaluation(db)
    return {"id": run.id, "duration_ms": run.duration_ms, "metrics_by_method": run.metrics_by_method}


@router.get("/evaluation/metrics")
async def get_eval_metrics(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    res = await db.execute(select(JGSearchEvalRun).order_by(JGSearchEvalRun.created_at.desc()).limit(5))
    return [
        {
            "id": r.id,
            "duration_ms": r.duration_ms,
            "metrics_by_method": r.metrics_by_method,
            "created_at": r.created_at.isoformat(),
        }
        for r in res.scalars().all()
    ]
