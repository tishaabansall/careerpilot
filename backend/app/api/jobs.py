"""Job discovery, hybrid search, personalized recommendations, saved jobs, feedback, and applications routes."""

import hashlib
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.cache import cache_service
from app.core.config import get_settings
from app.core.logging import LatencyTimer
from app.database.session import get_db
from app.models.job import Application, Job, JobFeedback, SavedJob
from app.models.user import User
from app.services.jobgraph_client import JobGraphUnavailableError, jobgraph_client
from app.schemas.job import (
    ApplicationCreate,
    ApplicationItem,
    ApplicationPrepResponse,
    ApplicationUpdate,
    JobDetail,
    JobFeedbackRequest,
    JobRecommendation,
    JobSearchFilters,
    JobSearchRequest,
    JobSearchResponse,
    RetrievalMetadata,
    SavedJobCreate,
    SavedJobItem,
)
from app.services.auth_service import get_or_create_preferences, get_or_create_profile
from app.services.ingestion_service import (
    ingest_job_records,
    parse_jobs_csv_bytes,
    parse_jobs_json_bytes,
)
from app.services.jobgraph_client import JobGraphUnavailableError, jobgraph_client
from app.services.ranking_service import ranking_service, serialize_job_summary
from app.services.retrieval_service import retrieval_service
from app.services.skill_gap_service import skill_gap_service

router = APIRouter(tags=["Jobs & Applications"])


@router.get("/jobs", response_model=dict)
async def list_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    job_type: str | None = None,
    work_mode: str | None = None,
    location: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = select(Job).options(selectinload(Job.skills))
    count_stmt = select(func.count(Job.id))
    if job_type:
        stmt = stmt.where(Job.job_type.ilike(job_type))
        count_stmt = count_stmt.where(Job.job_type.ilike(job_type))
    if work_mode:
        stmt = stmt.where(Job.work_mode.ilike(work_mode))
        count_stmt = count_stmt.where(Job.work_mode.ilike(work_mode))
    if location:
        stmt = stmt.where(Job.normalized_location.contains(location.lower()))
        count_stmt = count_stmt.where(Job.normalized_location.contains(location.lower()))

    total = int((await db.execute(count_stmt)).scalar() or 0)
    rows = (
        await db.execute(
            stmt.order_by(Job.posted_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()
    return {
        "items": [serialize_job_summary(j) for j in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/jobs/recommended", response_model=list[JobRecommendation])
async def get_recommended_jobs(
    limit: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[JobRecommendation]:
    profile = await get_or_create_profile(db, current_user.id)
    prefs = await get_or_create_preferences(db, current_user.id)

    skills_str = " ".join(s.name for s in profile.skills[:10])
    roles_str = " ".join(prefs.preferred_roles or [])
    interests_str = " ".join(prefs.career_interests or [])
    intent_query = f"{roles_str} {interests_str} {skills_str}".strip() or "AI Machine Learning Backend Software Internship"

    filters = JobSearchFilters(
        exclude_unpaid=bool(prefs.exclude_unpaid),
        job_type=prefs.job_types[0] if len(prefs.job_types or []) == 1 else None,
    )
    candidates, _ = await retrieval_service.retrieve_candidates(
        db, query=intent_query, filters=filters, candidate_pool_size=max(limit * 4, 60)
    )
    return await ranking_service.rank_jobs(
        db, user_id=current_user.id, candidates=candidates, apply_diversity=True, limit=limit
    )


@router.post("/jobs/search", response_model=JobSearchResponse)
async def search_jobs(
    payload: JobSearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobSearchResponse:
    cache_key = "search:" + hashlib.sha256(
        json.dumps(
            {"user": current_user.id, "req": payload.model_dump(mode="json")}, sort_keys=True
        ).encode()
    ).hexdigest()
    cached = await cache_service.get_json(cache_key)
    if cached:
        return JobSearchResponse(**cached)

    with LatencyTimer() as timer:
        prefs = await get_or_create_preferences(db, current_user.id)
        filters = payload.filters.model_copy()
        if prefs.exclude_unpaid:
            filters.exclude_unpaid = True

        settings = get_settings()
        jg_used = False
        if settings.jobgraph_enabled:
            try:
                jg_filters = {
                    "locations": [filters.location] if filters.location else [],
                    "employment_type": [filters.job_type] if filters.job_type else [],
                    "work_mode": [filters.work_mode] if filters.work_mode else [],
                    "min_stipend": filters.min_compensation,
                    "exclude_unpaid": bool(filters.exclude_unpaid),
                    "experience_level": filters.experience_level,
                    "skills": filters.skills or [],
                }
                jg_resp = await jobgraph_client.search_jobs(
                    query=payload.query,
                    filters=jg_filters,
                    retrieval_method="hybrid_reranked",
                    top_k=120,
                    page=1,
                    page_size=120,
                )
                jg_used = True
                stats = {
                    "source": "jobgraph",
                    "retrieval_method": jg_resp.get("retrieval_method", "hybrid_reranked"),
                    "jobgraph_latency_ms": jg_resp.get("latency_ms", 0.0),
                    "total_candidates": jg_resp.get("total_results", 0),
                }
            except JobGraphUnavailableError:
                jg_used = False

        if not jg_used:
            candidates, stats = await retrieval_service.retrieve_candidates(
                db, query=payload.query, filters=filters, candidate_pool_size=120
            )
        ranked = await ranking_service.rank_jobs(
            db,
            user_id=current_user.id if payload.personalize else None,
            candidates=candidates,
            apply_diversity=(payload.sort_by == "best_match"),
        )

        if payload.sort_by == "recent":
            ranked.sort(key=lambda r: r.job.posted_at, reverse=True)
        elif payload.sort_by == "highest_stipend":
            ranked.sort(key=lambda r: r.job.compensation_max or r.job.compensation_min or 0.0, reverse=True)
        elif payload.sort_by == "relevance":
            ranked.sort(key=lambda r: r.retrieval_metadata.rrf_score, reverse=True)

        total = len(ranked)
        start = (payload.page - 1) * payload.page_size
        page_items = ranked[start : start + payload.page_size]

    resp = JobSearchResponse(
        items=page_items,
        total=total,
        page=payload.page,
        page_size=payload.page_size,
        latency_ms=timer.elapsed_ms,
        retrieval_stats=stats,
    )
    await cache_service.set_json(cache_key, resp.model_dump(mode="json"), ttl_seconds=60)
    return resp


@router.get("/jobs/{job_id}", response_model=dict)
async def get_job_detail(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    res = await db.execute(
        select(Job).options(selectinload(Job.skills), selectinload(Job.embedding)).where(Job.id == job_id)
    )
    job = res.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    summary = serialize_job_summary(job)
    detail = JobDetail(
        **summary.model_dump(),
        company_description=job.company_description,
        description=job.description,
        responsibilities=job.responsibilities or [],
        required_qualifications=job.required_qualifications or [],
        preferred_qualifications=job.preferred_qualifications or [],
        application_url=job.application_url,
        application_deadline=job.application_deadline,
    )

    ranked = await ranking_service.rank_jobs(
        db,
        user_id=current_user.id,
        candidates=[(job, RetrievalMetadata(dense_score=0.78, sparse_score=0.7, rrf_score=0.03))],
        apply_diversity=False,
    )
    analysis = ranked[0] if ranked else None
    return {
        "job": detail,
        "match_analysis": analysis,
    }


@router.post("/jobs/compare", response_model=list[JobRecommendation])
async def compare_jobs(
    job_ids: list[str],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[JobRecommendation]:
    if not job_ids:
        return []
    res = await db.execute(
        select(Job).options(selectinload(Job.skills)).where(Job.id.in_(job_ids[:6]))
    )
    jobs = list(res.scalars().all())
    candidates = [(j, RetrievalMetadata(dense_score=0.75)) for j in jobs]
    return await ranking_service.rank_jobs(
        db, user_id=current_user.id, candidates=candidates, apply_diversity=False
    )


@router.post("/jobs/ingest")
async def ingest_jobs_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    content = await file.read()
    fname = (file.filename or "").lower()
    if fname.endswith(".json") or fname.endswith(".jsonl"):
        if fname.endswith(".jsonl"):
            from app.services.ingestion_service import RawJobRecord

            records = [
                RawJobRecord(**json.loads(line))
                for line in content.decode("utf-8").splitlines()
                if line.strip()
            ]
        else:
            records = parse_jobs_json_bytes(content)
    elif fname.endswith(".csv"):
        records = parse_jobs_csv_bytes(content)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Supported ingestion formats are .json, .jsonl, and .csv.",
        )

    result = await ingest_job_records(db, records, batch_size=250, generate_embeddings=True)
    return {"uploaded_by": current_user.email, **result}


@router.post("/jobs/{job_id}/feedback")
async def submit_job_feedback(
    job_id: str,
    payload: JobFeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    job_res = await db.execute(select(Job.id).where(Job.id == job_id))
    if job_res.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    fb = JobFeedback(
        user_id=current_user.id,
        job_id=job_id,
        feedback_type=payload.feedback_type,
        reason=payload.reason,
    )
    db.add(fb)
    await db.commit()
    return {"message": "Feedback recorded and will refine future rankings."}


@router.get("/saved-jobs", response_model=list[SavedJobItem])
async def list_saved_jobs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SavedJobItem]:
    res = await db.execute(
        select(SavedJob, Job)
        .join(Job, SavedJob.job_id == Job.id)
        .options(selectinload(Job.skills))
        .where(SavedJob.user_id == current_user.id)
        .order_by(SavedJob.created_at.desc())
    )
    rows = res.all()
    if not rows:
        return []

    candidates = [(job, RetrievalMetadata(dense_score=0.75)) for _, job in rows]
    ranked = await ranking_service.rank_jobs(
        db, user_id=current_user.id, candidates=candidates, apply_diversity=False
    )
    score_map = {r.job.id: r.scores.overall_score for r in ranked}
    return [
        SavedJobItem(
            id=saved.id,
            job_id=saved.job_id,
            notes=saved.notes,
            created_at=saved.created_at,
            job=serialize_job_summary(job),
            match_score=score_map.get(job.id),
        )
        for saved, job in rows
    ]


@router.post("/saved-jobs", response_model=SavedJobItem, status_code=status.HTTP_201_CREATED)
async def save_job(
    payload: SavedJobCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SavedJobItem:
    job_res = await db.execute(select(Job).options(selectinload(Job.skills)).where(Job.id == payload.job_id))
    job = job_res.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    existing = await db.execute(
        select(SavedJob).where(SavedJob.user_id == current_user.id, SavedJob.job_id == payload.job_id)
    )
    saved = existing.scalar_one_or_none()
    if saved is None:
        saved = SavedJob(user_id=current_user.id, job_id=payload.job_id, notes=payload.notes)
        db.add(saved)
        await db.commit()
        await db.refresh(saved)

    return SavedJobItem(
        id=saved.id,
        job_id=saved.job_id,
        notes=saved.notes,
        created_at=saved.created_at,
        job=serialize_job_summary(job),
        match_score=None,
    )


@router.delete("/saved-jobs/{job_id}")
async def remove_saved_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(
        select(SavedJob).where(SavedJob.user_id == current_user.id, SavedJob.job_id == job_id)
    )
    saved = res.scalar_one_or_none()
    if saved is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved job not found.")
    await db.delete(saved)
    await db.commit()
    return {"message": "Job removed from shortlist."}


@router.get("/applications", response_model=list[ApplicationItem])
async def list_applications(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ApplicationItem]:
    res = await db.execute(
        select(Application, Job)
        .join(Job, Application.job_id == Job.id)
        .options(selectinload(Job.skills))
        .where(Application.user_id == current_user.id)
        .order_by(Application.updated_at.desc())
    )
    return [
        ApplicationItem(
            id=app.id,
            job_id=app.job_id,
            status=app.status,
            applied_at=app.applied_at,
            interview_at=app.interview_at,
            follow_up_at=app.follow_up_at,
            notes=app.notes,
            prep_checklist=app.prep_checklist or [],
            history=app.history or [],
            created_at=app.created_at,
            updated_at=app.updated_at,
            job=serialize_job_summary(job),
        )
        for app, job in res.all()
    ]


@router.post("/applications", response_model=ApplicationItem, status_code=status.HTTP_201_CREATED)
async def create_application(
    payload: ApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApplicationItem:
    job_res = await db.execute(select(Job).options(selectinload(Job.skills)).where(Job.id == payload.job_id))
    job = job_res.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    existing = await db.execute(
        select(Application).where(Application.user_id == current_user.id, Application.job_id == payload.job_id)
    )
    app_row = existing.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if app_row is None:
        app_row = Application(
            user_id=current_user.id,
            job_id=payload.job_id,
            status=payload.status,
            notes=payload.notes,
            applied_at=now if payload.status == "Applied" else None,
            history=[{"status": payload.status, "at": now.isoformat()}],
        )
        db.add(app_row)
    else:
        app_row.status = payload.status
        if payload.notes is not None:
            app_row.notes = payload.notes
    await db.commit()
    await db.refresh(app_row)

    return ApplicationItem(
        id=app_row.id,
        job_id=app_row.job_id,
        status=app_row.status,
        applied_at=app_row.applied_at,
        interview_at=app_row.interview_at,
        follow_up_at=app_row.follow_up_at,
        notes=app_row.notes,
        prep_checklist=app_row.prep_checklist or [],
        history=app_row.history or [],
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
        job=serialize_job_summary(job),
    )


@router.patch("/applications/{application_id}", response_model=ApplicationItem)
async def update_application(
    application_id: str,
    payload: ApplicationUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApplicationItem:
    res = await db.execute(
        select(Application).where(Application.id == application_id, Application.user_id == current_user.id)
    )
    app_row = res.scalar_one_or_none()
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    now = datetime.now(timezone.utc)
    if payload.status is not None and payload.status != app_row.status:
        app_row.status = payload.status
        hist = list(app_row.history or [])
        hist.append({"status": payload.status, "at": now.isoformat()})
        app_row.history = hist
        if payload.status == "Applied" and app_row.applied_at is None:
            app_row.applied_at = now
    if payload.notes is not None:
        app_row.notes = payload.notes
    if payload.applied_at is not None:
        app_row.applied_at = payload.applied_at
    if payload.interview_at is not None:
        app_row.interview_at = payload.interview_at
    if payload.follow_up_at is not None:
        app_row.follow_up_at = payload.follow_up_at
    if payload.prep_checklist is not None:
        app_row.prep_checklist = payload.prep_checklist

    await db.commit()
    await db.refresh(app_row)

    job_res = await db.execute(select(Job).options(selectinload(Job.skills)).where(Job.id == app_row.job_id))
    job = job_res.scalar_one()
    return ApplicationItem(
        id=app_row.id,
        job_id=app_row.job_id,
        status=app_row.status,
        applied_at=app_row.applied_at,
        interview_at=app_row.interview_at,
        follow_up_at=app_row.follow_up_at,
        notes=app_row.notes,
        prep_checklist=app_row.prep_checklist or [],
        history=app_row.history or [],
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
        job=serialize_job_summary(job),
    )


@router.delete("/applications/{application_id}")
async def delete_application(
    application_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(
        select(Application).where(Application.id == application_id, Application.user_id == current_user.id)
    )
    app_row = res.scalar_one_or_none()
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    await db.delete(app_row)
    await db.commit()
    return {"message": "Application deleted."}


@router.get("/applications/{job_id}/prepare", response_model=ApplicationPrepResponse)
async def prepare_for_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApplicationPrepResponse:
    return await skill_gap_service.prepare_application(db, current_user.id, job_id)
