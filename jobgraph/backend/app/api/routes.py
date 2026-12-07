"""JobGraph API routes for search, jobs, index management, ingestion, and evaluation."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.session import get_db
from app.evaluation.evaluator import run_evaluation
from app.ingestion.pipeline import ingest_records, parse_jsonl_file
from app.models.job import IngestionRun, Job, JobEmbedding
from app.retrieval.engine import _to_result_item, search_jobs
from app.schemas.search import (
    CompareMethodResult,
    CompareResponse,
    EvaluationResponse,
    IndexStatsResponse,
    IngestionRequest,
    IngestionStatusResponse,
    JobResultItem,
    RetrievalMetadata,
    SearchFilters,
    SearchRequest,
    SearchResponse,
)

settings = get_settings()
router = APIRouter()

_LAST_EVALUATION: Optional[EvaluationResponse] = None


def verify_api_key(x_api_key: Optional[str] = Header(default=None, alias="X-API-Key")) -> None:
    if settings.jobgraph_api_key and x_api_key != settings.jobgraph_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing JobGraph API key",
        )


async def _execute_search(
    payload: SearchRequest,
    method: str,
    db: AsyncSession,
) -> SearchResponse:
    results, total, latency_ms = await search_jobs(
        db,
        query=payload.query,
        filters=payload.filters,
        method=method,  # type: ignore[arg-type]
        top_k=payload.top_k,
        page=payload.page,
        page_size=payload.page_size,
    )
    return SearchResponse(
        query=payload.query,
        retrieval_method=method,
        total_results=total,
        page=payload.page,
        page_size=payload.page_size,
        latency_ms=latency_ms,
        results=results,
    )


@router.post("/search/keyword", response_model=SearchResponse, dependencies=[Depends(verify_api_key)])
async def search_keyword(payload: SearchRequest, db: AsyncSession = Depends(get_db)) -> SearchResponse:
    return await _execute_search(payload, "keyword", db)


@router.post("/search/semantic", response_model=SearchResponse, dependencies=[Depends(verify_api_key)])
async def search_semantic(payload: SearchRequest, db: AsyncSession = Depends(get_db)) -> SearchResponse:
    return await _execute_search(payload, "semantic", db)


@router.post("/search/hybrid", response_model=SearchResponse, dependencies=[Depends(verify_api_key)])
async def search_hybrid(payload: SearchRequest, db: AsyncSession = Depends(get_db)) -> SearchResponse:
    return await _execute_search(payload, "hybrid", db)


@router.post("/search/reranked", response_model=SearchResponse, dependencies=[Depends(verify_api_key)])
async def search_reranked(payload: SearchRequest, db: AsyncSession = Depends(get_db)) -> SearchResponse:
    return await _execute_search(payload, "hybrid_reranked", db)


@router.post("/search/compare", response_model=CompareResponse, dependencies=[Depends(verify_api_key)])
async def search_compare(payload: SearchRequest, db: AsyncSession = Depends(get_db)) -> CompareResponse:
    comparisons: list[CompareMethodResult] = []
    for method in ["keyword", "semantic", "hybrid", "hybrid_reranked"]:
        res = await _execute_search(payload, method, db)
        comparisons.append(
            CompareMethodResult(
                method=method,
                latency_ms=res.latency_ms,
                total_results=res.total_results,
                top_job_ids=[r.job_id for r in res.results[:5]],
            )
        )
    return CompareResponse(query=payload.query, comparisons=comparisons)


@router.get("/jobs/{job_id}", response_model=JobResultItem, dependencies=[Depends(verify_api_key)])
async def get_job_details(job_id: str, db: AsyncSession = Depends(get_db)) -> JobResultItem:
    res = await db.execute(select(Job).where(Job.id == job_id))
    job = res.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found in JobGraph")
    return _to_result_item(job, RetrievalMetadata())


@router.get("/jobs", response_model=dict, dependencies=[Depends(verify_api_key)])
async def list_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    include_expired: bool = False,
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = select(Job)
    count_stmt = select(func.count(Job.id))
    if not include_expired:
        stmt = stmt.where(Job.status == "active")
        count_stmt = count_stmt.where(Job.status == "active")
    total = int((await db.execute(count_stmt)).scalar() or 0)
    rows = (
        await db.execute(stmt.order_by(Job.posted_at.desc()).offset((page - 1) * page_size).limit(page_size))
    ).scalars().all()
    return {
        "items": [_to_result_item(j, RetrievalMetadata()) for j in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/index/stats", response_model=IndexStatsResponse, dependencies=[Depends(verify_api_key)])
async def index_stats(db: AsyncSession = Depends(get_db)) -> IndexStatsResponse:
    total = int((await db.execute(select(func.count(Job.id)))).scalar() or 0)
    active = int((await db.execute(select(func.count(Job.id)).where(Job.status == "active"))).scalar() or 0)
    expired = int((await db.execute(select(func.count(Job.id)).where(Job.status == "expired"))).scalar() or 0)
    embeds = int((await db.execute(select(func.count(JobEmbedding.id)))).scalar() or 0)
    return IndexStatsResponse(
        total_jobs=total,
        active_jobs=active,
        expired_jobs=expired,
        total_embeddings=embeds,
        embedding_model=settings.embedding_model_name,
        embedding_dim=settings.embedding_dim,
    )


@router.get("/index/health")
async def index_health(db: AsyncSession = Depends(get_db)) -> dict:
    total = int((await db.execute(select(func.count(Job.id)))).scalar() or 0)
    return {"status": "healthy", "indexed_jobs": total, "service": "jobgraph"}


@router.post("/ingestion/run", response_model=IngestionStatusResponse, dependencies=[Depends(verify_api_key)])
async def run_ingestion(payload: IngestionRequest, db: AsyncSession = Depends(get_db)) -> IngestionStatusResponse:
    default_path = Path(__file__).resolve().parents[4] / "data" / "jobs_5000.jsonl"
    target_path = Path(payload.source_path) if payload.source_path else default_path
    if not target_path.exists():
        raise HTTPException(status_code=404, detail=f"Dataset not found at {target_path}")
    records = parse_jsonl_file(target_path, limit=payload.limit)
    run = await ingest_records(db, records, source_name=payload.source_name, is_synthetic=payload.is_synthetic)
    return IngestionStatusResponse(
        run_id=run.id,
        source=run.source,
        status=run.status,
        records_processed=run.records_processed,
        records_inserted=run.records_inserted,
        records_updated=run.records_updated,
        records_skipped=run.records_skipped,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


@router.get("/ingestion/status", response_model=list[IngestionStatusResponse], dependencies=[Depends(verify_api_key)])
async def ingestion_status(db: AsyncSession = Depends(get_db)) -> list[IngestionStatusResponse]:
    runs = (await db.execute(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(10))).scalars().all()
    return [
        IngestionStatusResponse(
            run_id=r.id,
            source=r.source,
            status=r.status,
            records_processed=r.records_processed,
            records_inserted=r.records_inserted,
            records_updated=r.records_updated,
            records_skipped=r.records_skipped,
            started_at=r.started_at,
            completed_at=r.completed_at,
        )
        for r in runs
    ]


@router.post("/evaluation/run", response_model=EvaluationResponse, dependencies=[Depends(verify_api_key)])
async def trigger_evaluation(db: AsyncSession = Depends(get_db)) -> EvaluationResponse:
    global _LAST_EVALUATION
    _LAST_EVALUATION = await run_evaluation(db)
    return _LAST_EVALUATION


@router.get("/evaluation/metrics", response_model=EvaluationResponse, dependencies=[Depends(verify_api_key)])
async def get_evaluation_metrics(db: AsyncSession = Depends(get_db)) -> EvaluationResponse:
    global _LAST_EVALUATION
    if _LAST_EVALUATION is None:
        _LAST_EVALUATION = await run_evaluation(db)
    return _LAST_EVALUATION
