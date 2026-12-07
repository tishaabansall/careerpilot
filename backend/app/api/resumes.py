"""Resume upload, parsing, structured analysis, and profile synchronization endpoints."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import Resume, User
from app.schemas.auth import CandidateProfileResponse, CandidateProfileUpdateRequest
from app.schemas.resume import ResumeResponse, ResumeStructuredExtraction
from app.services.auth_service import update_profile
from app.services.resume_service import analyze_and_sync_resume, save_and_parse_resume

router = APIRouter(prefix="/resumes", tags=["Resumes"])


def _to_resume_response(r: Resume) -> ResumeResponse:
    structured = ResumeStructuredExtraction(**r.structured_data) if r.structured_data else None
    return ResumeResponse(
        id=r.id,
        user_id=r.user_id,
        filename=r.filename,
        file_size_bytes=r.file_size_bytes,
        extraction_method=r.extraction_method,
        analysis_status=r.analysis_status,
        analysis_error=r.analysis_error,
        structured_data=structured,
        is_active=r.is_active,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    auto_analyze: bool = True,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    resume = await save_and_parse_resume(db, current_user, file)
    if auto_analyze:
        resume = await analyze_and_sync_resume(db, current_user, resume)
    return _to_resume_response(resume)


@router.get("", response_model=list[ResumeResponse])
async def list_resumes(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ResumeResponse]:
    res = await db.execute(
        select(Resume).where(Resume.user_id == current_user.id).order_by(Resume.created_at.desc())
    )
    return [_to_resume_response(r) for r in res.scalars().all()]


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    res = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == current_user.id)
    )
    resume = res.scalar_one_or_none()
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return _to_resume_response(resume)


@router.post("/{resume_id}/analyze", response_model=ResumeResponse)
async def analyze_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    res = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == current_user.id)
    )
    resume = res.scalar_one_or_none()
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    analyzed = await analyze_and_sync_resume(db, current_user, resume)
    return _to_resume_response(analyzed)


@router.put("/{resume_id}/profile", response_model=CandidateProfileResponse)
async def update_profile_from_resume(
    resume_id: str,
    payload: CandidateProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CandidateProfileResponse:
    res = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == current_user.id)
    )
    if res.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return await update_profile(db, current_user, payload)
