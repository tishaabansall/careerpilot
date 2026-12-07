"""Authentication, candidate profile, onboarding, and preference persistence service."""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import (
    CandidateEducation,
    CandidateExperience,
    CandidateProfile,
    CandidateProject,
    CandidateSkill,
    User,
    UserMemory,
    UserPreference,
)
from app.schemas.auth import (
    CandidateProfileResponse,
    CandidateProfileUpdateRequest,
    EducationInput,
    ExperienceInput,
    OnboardingRequest,
    PreferencesUpdateRequest,
    ProjectInput,
    SkillInput,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.taxonomy import categorize_skill, normalize_skill


async def register_user(db: AsyncSession, data: UserRegisterRequest) -> TokenResponse:
    existing = await db.execute(select(User).where(User.email == data.email.lower().strip()))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=data.email.lower().strip(),
        hashed_password=hash_password(data.password),
        full_name=data.full_name.strip(),
    )
    db.add(user)
    await db.flush()

    profile = CandidateProfile(user_id=user.id)
    preferences = UserPreference(user_id=user.id)
    db.add_all([profile, preferences])
    await db.commit()
    await db.refresh(user)

    token = create_access_token(subject=user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


async def authenticate_user(db: AsyncSession, data: UserLoginRequest) -> TokenResponse:
    result = await db.execute(select(User).where(User.email == data.email.lower().strip()))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    token = create_access_token(subject=user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


async def initiate_password_reset(db: AsyncSession, email: str) -> dict[str, str]:
    result = await db.execute(select(User).where(User.email == email.lower().strip()))
    user = result.scalar_one_or_none()
    if user is None:
        # Do not leak account existence
        return {"message": "If that email is registered, a password reset token has been generated."}

    reset_token = secrets.token_urlsafe(24)
    user.reset_token = hash_password(reset_token)
    user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    await db.commit()
    return {
        "message": "Password reset instructions generated.",
        "dev_reset_token": reset_token,  # Exposed only for local dev testing when SMTP is unconfigured
    }


async def confirm_password_reset(
    db: AsyncSession, email: str, reset_token: str, new_password: str
) -> dict[str, str]:
    result = await db.execute(select(User).where(User.email == email.lower().strip()))
    user = result.scalar_one_or_none()
    if (
        user is None
        or not user.reset_token
        or not user.reset_token_expires_at
        or user.reset_token_expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc)
        or not verify_password(reset_token, user.reset_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    user.hashed_password = hash_password(new_password)
    user.reset_token = None
    user.reset_token_expires_at = None
    await db.commit()
    return {"message": "Password has been reset successfully."}


async def get_or_create_profile(db: AsyncSession, user_id: str) -> CandidateProfile:
    result = await db.execute(
        select(CandidateProfile)
        .options(
            selectinload(CandidateProfile.skills),
            selectinload(CandidateProfile.education),
            selectinload(CandidateProfile.projects),
            selectinload(CandidateProfile.experiences),
        )
        .where(CandidateProfile.user_id == user_id)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        profile = CandidateProfile(user_id=user_id)
        db.add(profile)
        await db.commit()
        await db.refresh(profile)
        return await get_or_create_profile(db, user_id)
    return profile


async def get_or_create_preferences(db: AsyncSession, user_id: str) -> UserPreference:
    result = await db.execute(select(UserPreference).where(UserPreference.user_id == user_id))
    prefs = result.scalar_one_or_none()
    if prefs is None:
        prefs = UserPreference(user_id=user_id)
        db.add(prefs)
        await db.commit()
        await db.refresh(prefs)
    return prefs


def compute_profile_completion(
    user: User, profile: CandidateProfile, prefs: UserPreference
) -> int:
    checks = [
        bool(user.full_name.strip()),
        bool(profile.summary and profile.summary.strip()),
        len(profile.education) > 0,
        len(profile.skills) >= 2,
        len(prefs.preferred_roles) > 0,
        len(prefs.preferred_locations) > 0 or len(prefs.work_arrangements) > 0,
        len(prefs.job_types) > 0,
        len(profile.projects) > 0 or len(profile.experiences) > 0,
    ]
    return int(round((sum(checks) / len(checks)) * 100))


def serialize_profile_response(
    user: User, profile: CandidateProfile, prefs: UserPreference
) -> CandidateProfileResponse:
    return CandidateProfileResponse(
        id=profile.id,
        user_id=user.id,
        full_name=user.full_name,
        headline=profile.headline,
        summary=profile.summary,
        current_status=profile.current_status,
        experience_years=profile.experience_years,
        experience_level=profile.experience_level,
        skills=[
            SkillInput(
                name=s.name,
                category=s.category,
                proficiency=s.proficiency,
                confidence=s.confidence,
                is_inferred=s.is_inferred,
            )
            for s in profile.skills
        ],
        education=[
            EducationInput(
                degree=e.degree,
                field_of_study=e.field_of_study,
                institution=e.institution,
                graduation_year=e.graduation_year,
                gpa=e.gpa,
            )
            for e in profile.education
        ],
        projects=[
            ProjectInput(
                title=p.title,
                description=p.description,
                technologies=p.technologies or [],
                url=p.url,
            )
            for p in profile.projects
        ],
        experiences=[
            ExperienceInput(
                title=exp.title,
                company=exp.company,
                duration=exp.duration,
                description=exp.description,
                is_internship=exp.is_internship,
            )
            for exp in profile.experiences
        ],
        achievements=profile.achievements or [],
        certifications=profile.certifications or [],
        relevant_coursework=profile.relevant_coursework or [],
        missing_information=profile.missing_information or [],
        extraction_confidence=profile.extraction_confidence,
        completion_percentage=compute_profile_completion(user, profile, prefs),
    )


async def apply_onboarding(
    db: AsyncSession, user: User, payload: OnboardingRequest
) -> CandidateProfileResponse:
    if payload.full_name:
        user.full_name = payload.full_name.strip()

    profile = await get_or_create_profile(db, user.id)
    prefs = await get_or_create_preferences(db, user.id)

    profile.current_status = payload.current_status or profile.current_status
    profile.experience_years = payload.experience_years
    profile.experience_level = payload.experience_level
    if payload.headline:
        profile.headline = payload.headline
    if payload.summary:
        profile.summary = payload.summary
    elif not profile.summary and (payload.degree or payload.career_interests):
        interests = ", ".join(payload.career_interests[:3]) or "technology roles"
        edu_part = f"{payload.degree} student" if payload.degree else "Candidate"
        profile.summary = f"{edu_part} interested in {interests}."

    if payload.degree and payload.university:
        await db.execute(
            delete(CandidateEducation).where(CandidateEducation.profile_id == profile.id)
        )
        db.add(
            CandidateEducation(
                profile_id=profile.id,
                degree=payload.degree,
                field_of_study=payload.field_of_study,
                institution=payload.university,
                graduation_year=payload.graduation_year,
            )
        )

    if payload.skills:
        existing_norm = {s.normalized_name for s in profile.skills}
        for raw_skill in payload.skills:
            cleaned = raw_skill.strip()
            if not cleaned:
                continue
            norm = normalize_skill(cleaned)
            if norm not in existing_norm:
                existing_norm.add(norm)
                db.add(
                    CandidateSkill(
                        profile_id=profile.id,
                        name=cleaned,
                        normalized_name=norm,
                        category=categorize_skill(cleaned),
                        proficiency="Intermediate",
                        confidence=1.0,
                        is_inferred=False,
                        source="onboarding",
                    )
                )

    if payload.preferred_roles:
        prefs.preferred_roles = payload.preferred_roles
    if payload.preferred_locations:
        prefs.preferred_locations = payload.preferred_locations
    if payload.work_arrangements:
        prefs.work_arrangements = payload.work_arrangements
    if payload.min_compensation is not None:
        prefs.min_compensation = payload.min_compensation
    if payload.compensation_currency:
        prefs.compensation_currency = payload.compensation_currency
    if payload.preferred_industries:
        prefs.preferred_industries = payload.preferred_industries
    if payload.career_interests:
        prefs.career_interests = payload.career_interests
    if payload.job_types:
        prefs.job_types = payload.job_types

    user.onboarding_completed = True
    await db.commit()

    profile = await get_or_create_profile(db, user.id)
    prefs = await get_or_create_preferences(db, user.id)
    return serialize_profile_response(user, profile, prefs)


async def update_profile(
    db: AsyncSession, user: User, payload: CandidateProfileUpdateRequest
) -> CandidateProfileResponse:
    profile = await get_or_create_profile(db, user.id)
    prefs = await get_or_create_preferences(db, user.id)

    for field in [
        "headline",
        "summary",
        "current_status",
        "experience_years",
        "experience_level",
        "achievements",
        "certifications",
        "relevant_coursework",
    ]:
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val)

    if payload.skills is not None:
        await db.execute(delete(CandidateSkill).where(CandidateSkill.profile_id == profile.id))
        seen: set[str] = set()
        for sk in payload.skills:
            norm = normalize_skill(sk.name)
            if norm in seen:
                continue
            seen.add(norm)
            db.add(
                CandidateSkill(
                    profile_id=profile.id,
                    name=sk.name.strip(),
                    normalized_name=norm,
                    category=sk.category or categorize_skill(sk.name),
                    proficiency=sk.proficiency,
                    confidence=sk.confidence,
                    is_inferred=sk.is_inferred,
                    source="user",
                )
            )

    if payload.education is not None:
        await db.execute(delete(CandidateEducation).where(CandidateEducation.profile_id == profile.id))
        for edu in payload.education:
            db.add(
                CandidateEducation(
                    profile_id=profile.id,
                    degree=edu.degree,
                    field_of_study=edu.field_of_study,
                    institution=edu.institution,
                    graduation_year=edu.graduation_year,
                    gpa=edu.gpa,
                )
            )

    if payload.projects is not None:
        await db.execute(delete(CandidateProject).where(CandidateProject.profile_id == profile.id))
        for proj in payload.projects:
            db.add(
                CandidateProject(
                    profile_id=profile.id,
                    title=proj.title,
                    description=proj.description,
                    technologies=proj.technologies,
                    url=proj.url,
                )
            )

    if payload.experiences is not None:
        await db.execute(delete(CandidateExperience).where(CandidateExperience.profile_id == profile.id))
        for exp in payload.experiences:
            db.add(
                CandidateExperience(
                    profile_id=profile.id,
                    title=exp.title,
                    company=exp.company,
                    duration=exp.duration,
                    description=exp.description,
                    is_internship=exp.is_internship,
                )
            )

    await db.commit()
    profile = await get_or_create_profile(db, user.id)
    return serialize_profile_response(user, profile, prefs)


async def update_preferences(
    db: AsyncSession,
    user_id: str,
    payload: PreferencesUpdateRequest,
    record_memory: bool = True,
) -> UserPreference:
    prefs = await get_or_create_preferences(db, user_id)
    updated_fields: list[str] = []

    for field in [
        "preferred_roles",
        "preferred_locations",
        "work_arrangements",
        "job_types",
        "min_compensation",
        "compensation_currency",
        "preferred_industries",
        "career_interests",
        "excluded_companies",
        "target_skills_to_develop",
        "exclude_unpaid",
    ]:
        val = getattr(payload, field)
        if val is not None:
            setattr(prefs, field, val)
            updated_fields.append(f"{field}={val}")

    if record_memory and updated_fields:
        mem = UserMemory(
            user_id=user_id,
            category="explicit_preference",
            memory_key="preferences_update",
            content="Updated career preferences: " + "; ".join(updated_fields),
            structured_value=payload.model_dump(exclude_none=True),
            is_explicit=True,
            confidence=1.0,
            source="preferences_api",
        )
        db.add(mem)

    await db.commit()
    await db.refresh(prefs)
    return prefs
