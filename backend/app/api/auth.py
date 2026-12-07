"""Authentication, onboarding, profile, preferences, and account management API routes."""

from fastapi import APIRouter, Depends, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import bearer_scheme, enforce_rate_limit, get_current_user
from app.core.cache import cache_service
from app.database.session import get_db
from app.models.job import Application, SavedJob
from app.models.user import User, UserMemory
from app.schemas.auth import (
    CandidateProfileResponse,
    CandidateProfileUpdateRequest,
    OnboardingRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PreferencesResponse,
    PreferencesUpdateRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth_service import (
    apply_onboarding,
    authenticate_user,
    confirm_password_reset,
    get_or_create_preferences,
    get_or_create_profile,
    initiate_password_reset,
    register_user,
    serialize_profile_response,
    update_preferences,
    update_profile,
)

router = APIRouter(tags=["Authentication & Profile"])


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(enforce_rate_limit)])
async def register(payload: UserRegisterRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    return await register_user(db, payload)


@router.post("/auth/login", response_model=TokenResponse, dependencies=[Depends(enforce_rate_limit)])
async def login(payload: UserLoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    return await authenticate_user(db, payload)


@router.post("/auth/logout")
async def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    if credentials and credentials.credentials:
        await cache_service.set_json(f"revoked_token:{credentials.credentials}", True, ttl_seconds=86400)
    return {"message": f"User {current_user.email} logged out."}


@router.post("/auth/password-reset/request")
async def request_password_reset(
    payload: PasswordResetRequest, db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    return await initiate_password_reset(db, payload.email)


@router.post("/auth/password-reset/confirm")
async def confirm_reset(
    payload: PasswordResetConfirmRequest, db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    return await confirm_password_reset(db, payload.email, payload.reset_token, payload.new_password)


@router.get("/auth/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post("/auth/onboarding", response_model=CandidateProfileResponse)
async def submit_onboarding(
    payload: OnboardingRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CandidateProfileResponse:
    return await apply_onboarding(db, current_user, payload)


@router.get("/profile", response_model=CandidateProfileResponse)
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CandidateProfileResponse:
    profile = await get_or_create_profile(db, current_user.id)
    prefs = await get_or_create_preferences(db, current_user.id)
    return serialize_profile_response(current_user, profile, prefs)


@router.put("/profile", response_model=CandidateProfileResponse)
async def edit_profile(
    payload: CandidateProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CandidateProfileResponse:
    return await update_profile(db, current_user, payload)


@router.get("/preferences", response_model=PreferencesResponse)
async def get_preferences(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PreferencesResponse:
    prefs = await get_or_create_preferences(db, current_user.id)
    return PreferencesResponse.model_validate(prefs)


@router.put("/preferences", response_model=PreferencesResponse)
async def put_preferences(
    payload: PreferencesUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PreferencesResponse:
    prefs = await update_preferences(db, current_user.id, payload, record_memory=True)
    return PreferencesResponse.model_validate(prefs)


@router.get("/account/export")
async def export_user_data(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    profile = await get_or_create_profile(db, current_user.id)
    prefs = await get_or_create_preferences(db, current_user.id)
    prof_data = serialize_profile_response(current_user, profile, prefs).model_dump(mode="json")

    mem_res = await db.execute(select(UserMemory).where(UserMemory.user_id == current_user.id))
    saved_res = await db.execute(select(SavedJob).where(SavedJob.user_id == current_user.id))
    app_res = await db.execute(select(Application).where(Application.user_id == current_user.id))

    return {
        "user": UserResponse.model_validate(current_user).model_dump(mode="json"),
        "profile": prof_data,
        "preferences": PreferencesResponse.model_validate(prefs).model_dump(mode="json"),
        "memories": [
            {"id": m.id, "category": m.category, "key": m.memory_key, "content": m.content}
            for m in mem_res.scalars().all()
        ],
        "saved_job_ids": [s.job_id for s in saved_res.scalars().all()],
        "applications": [
            {"job_id": a.job_id, "status": a.status, "notes": a.notes}
            for a in app_res.scalars().all()
        ],
    }


@router.delete("/account", status_code=status.HTTP_200_OK)
async def delete_account(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await db.delete(current_user)
    await db.commit()
    return {"message": "Account and associated personal data deleted."}
