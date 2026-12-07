"""Deterministic personalized job ranking, explainability, feedback adjustment, and diversity engine."""

from collections import defaultdict
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.job import Job, JobFeedback, SavedJob
from app.models.user import CandidateProfile, UserPreference
from app.schemas.job import (
    JobRecommendation,
    JobSummary,
    RetrievalMetadata,
    ScoreBreakdown,
)
from app.services.taxonomy import (
    ROLE_FAMILIES,
    normalize_location,
    skills_are_related,
)

# Simple approximate INR conversion for cross-currency stipend comparison
CURRENCY_TO_INR_MONTHLY: dict[str, float] = {
    "INR": 1.0,
    "USD": 84.0,
    "EUR": 90.0,
    "GBP": 106.0,
}


def serialize_job_summary(job: Job) -> JobSummary:
    req = [sk.name for sk in job.skills if sk.requirement_type == "required"]
    pref = [sk.name for sk in job.skills if sk.requirement_type == "preferred"]
    return JobSummary(
        id=job.id,
        title=job.title,
        company=job.company,
        location=job.location,
        work_mode=job.work_mode,
        job_type=job.job_type,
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
        freshness_status=job.freshness_status,
        is_synthetic=job.is_synthetic,
        source=job.source,
        posted_at=job.posted_at,
        required_skills=req,
        preferred_skills=pref,
    )


def _compute_skills_score(
    candidate_skills: set[str],
    job: Job,
) -> tuple[float, list[str], list[str], list[str]]:
    req_skills = [sk for sk in job.skills if sk.requirement_type == "required"]
    pref_skills = [sk for sk in job.skills if sk.requirement_type == "preferred"]

    if not candidate_skills:
        missing_req = [sk.name for sk in req_skills]
        missing_pref = [sk.name for sk in pref_skills]
        return 35.0, [], missing_req, missing_pref

    matching: list[str] = []
    missing_req: list[str] = []
    missing_pref: list[str] = []

    req_points = 0.0
    for sk in req_skills:
        if sk.normalized_name in candidate_skills:
            req_points += 1.0
            matching.append(sk.name)
        elif any(skills_are_related(cs, sk.normalized_name) for cs in candidate_skills):
            req_points += 0.65
            matching.append(f"{sk.name} (related)")
        else:
            missing_req.append(sk.name)

    pref_points = 0.0
    for sk in pref_skills:
        if sk.normalized_name in candidate_skills:
            pref_points += 1.0
            if sk.name not in matching:
                matching.append(sk.name)
        elif any(skills_are_related(cs, sk.normalized_name) for cs in candidate_skills):
            pref_points += 0.6
        else:
            missing_pref.append(sk.name)

    req_ratio = (req_points / len(req_skills)) if req_skills else 0.7
    pref_ratio = (pref_points / len(pref_skills)) if pref_skills else 0.7
    raw_score = (0.78 * req_ratio + 0.22 * pref_ratio) * 100.0

    # Penalty for missing critical required skills
    if len(missing_req) >= 3:
        raw_score = max(raw_score - 12.0, 0.0)
    elif len(missing_req) == 2 and len(req_skills) <= 4:
        raw_score = max(raw_score - 6.0, 0.0)

    return round(min(max(raw_score, 0.0), 100.0), 1), matching, missing_req, missing_pref


def _compute_semantic_score(meta: RetrievalMetadata) -> float:
    dense = max(min(meta.dense_score, 1.0), 0.0)
    rerank = meta.rerank_score if meta.rerank_score is not None else dense
    # Calibrate cosine / rerank into 0-100 range
    blended = 0.55 * dense + 0.45 * rerank
    calibrated = min(max((blended - 0.05) / 0.75, 0.0), 1.0) * 100.0
    return round(max(calibrated, 15.0 if dense > 0 else 0.0), 1)


def _compute_experience_score(profile: Optional[CandidateProfile], job: Job) -> tuple[float, Optional[str]]:
    cand_years = profile.experience_years if profile else 0.0
    job_level = job.experience_level.lower()
    min_req = job.min_experience_years

    if job.job_type.lower() == "internship" or "intern" in job_level:
        if cand_years <= 2.0:
            return 95.0, None
        return 75.0, "Internship role may target earlier-career candidates."

    diff = min_req - cand_years
    if diff <= 0:
        return 96.0, None
    if diff <= 1.0:
        return 78.0, f"Role prefers ~{min_req:g}+ yrs experience (close to your {cand_years:g} yrs)."
    if diff <= 2.5:
        return 48.0, f"Role requires {min_req:g}+ yrs experience vs your {cand_years:g} yrs."
    return 20.0, f"Significant experience gap: requires {min_req:g}+ yrs vs your {cand_years:g} yrs."


def _compute_location_score(prefs: Optional[UserPreference], job: Job) -> tuple[float, Optional[str], Optional[str]]:
    if prefs is None or (not prefs.preferred_locations and not prefs.work_arrangements):
        return 70.0, None, None

    pref_locs = {normalize_location(loc) for loc in prefs.preferred_locations}
    pref_modes = {m.strip().lower() for m in prefs.work_arrangements}
    job_loc = job.normalized_location
    job_mode = job.work_mode.lower()

    mode_match = not pref_modes or job_mode in pref_modes
    loc_match = not pref_locs or any(pl in job_loc or job_loc in pl for pl in pref_locs) or "remote" in pref_locs

    if job_mode == "remote" and ("remote" in pref_modes or not pref_modes):
        return 95.0, "Remote arrangement aligns with your preferences.", None
    if loc_match and mode_match:
        return 100.0, f"Location ({job.location}) and work mode ({job.work_mode}) match your preferences.", None
    if loc_match or mode_match:
        return 68.0, f"Partial location/work-mode fit ({job.location}, {job.work_mode}).", None
    return 25.0, None, f"Location/mode ({job.location}, {job.work_mode}) differs from your preferences."


def _compute_role_score(prefs: Optional[UserPreference], profile: Optional[CandidateProfile], job: Job) -> tuple[float, Optional[str]]:
    pref_roles = [r.lower() for r in (prefs.preferred_roles if prefs else [])]
    interests = [i.lower() for i in (prefs.career_interests if prefs else [])]
    all_targets = pref_roles + interests
    if not all_targets:
        return 65.0, None

    title_lower = job.title.lower()
    family_lower = job.job_family.lower()

    for target in all_targets:
        if target in title_lower or title_lower in target:
            return 100.0, f"Title '{job.title}' directly matches your target role '{target.title()}'."

    for target in all_targets:
        for fam, members in ROLE_FAMILIES.items():
            if any(m in target or target in m for m in members) and (
                fam in family_lower or any(m in title_lower for m in members)
            ):
                return 82.0, f"Role falls in your preferred '{fam.title()}' career family."

    if any(t in job.industry.lower() or t in job.description.lower()[:300] for t in all_targets):
        return 70.0, None

    return 35.0, None


def _compute_stipend_score(prefs: Optional[UserPreference], job: Job) -> tuple[float, Optional[str], Optional[str]]:
    if job.is_unpaid:
        if prefs and prefs.exclude_unpaid:
            return 0.0, None, "Unpaid position conflicts with your preference against unpaid roles."
        return 25.0, None, "Listing is unpaid."

    if job.compensation_min is None and job.compensation_max is None:
        # Unknown compensation is treated neutrally, NOT as zero
        return 60.0, None, "Compensation / stipend is not disclosed."

    if prefs is None or prefs.min_compensation is None or prefs.min_compensation <= 0:
        return 85.0, "Advertised compensation is disclosed.", None

    def to_monthly_inr(amount: float, currency: str, period: str) -> float:
        rate = CURRENCY_TO_INR_MONTHLY.get(currency.upper(), 1.0)
        monthly = amount / 12.0 if period == "year" else amount
        return monthly * rate

    job_top = job.compensation_max or job.compensation_min or 0.0
    job_monthly_inr = to_monthly_inr(job_top, job.compensation_currency, job.compensation_period)
    pref_period = "year" if job.compensation_period == "year" and prefs.min_compensation > 200000 else "month"
    pref_monthly_inr = to_monthly_inr(prefs.min_compensation, prefs.compensation_currency, pref_period)

    if job_monthly_inr >= pref_monthly_inr:
        return 100.0, f"Compensation ({job.compensation_currency} {int(job_top):,}/{job.compensation_period}) meets your target.", None
    ratio = job_monthly_inr / max(pref_monthly_inr, 1.0)
    if ratio >= 0.75:
        return 65.0, None, "Compensation is slightly below your target minimum."
    return 25.0, None, f"Compensation ({job.compensation_currency} {int(job_top):,}/{job.compensation_period}) is below your target."


class PersonalizedRankingService:
    """Computes deterministic weighted recommendations with feedback & diversity."""

    async def rank_jobs(
        self,
        db: AsyncSession,
        user_id: Optional[str],
        candidates: list[tuple[Job, RetrievalMetadata]],
        apply_diversity: bool = True,
        limit: Optional[int] = None,
    ) -> list[JobRecommendation]:
        if not candidates:
            return []

        settings = get_settings()
        weights = settings.ranking_weights

        profile: Optional[CandidateProfile] = None
        prefs: Optional[UserPreference] = None
        saved_ids: set[str] = set()
        feedback_adjustments: dict[str, float] = defaultdict(float)
        excluded_companies: set[str] = set()

        if user_id:
            from app.services.auth_service import get_or_create_preferences, get_or_create_profile

            profile = await get_or_create_profile(db, user_id)
            prefs = await get_or_create_preferences(db, user_id)
            excluded_companies = {c.strip().lower() for c in (prefs.excluded_companies or [])}

            saved_res = await db.execute(select(SavedJob.job_id).where(SavedJob.user_id == user_id))
            saved_ids = set(saved_res.scalars().all())

            fb_res = await db.execute(select(JobFeedback).where(JobFeedback.user_id == user_id))
            job_map_for_fb = {j.id: j for j, _ in candidates}
            for fb in fb_res.scalars().all():
                if fb.feedback_type == "relevant":
                    fb_job = job_map_for_fb.get(fb.job_id)
                    if fb_job:
                        feedback_adjustments[fb_job.job_family] += 4.0
                elif fb.feedback_type in {"not_relevant", "not_interested"}:
                    feedback_adjustments[f"job:{fb.job_id}"] -= 25.0
                elif fb.feedback_type == "already_applied":
                    feedback_adjustments[f"job:{fb.job_id}"] -= 15.0

        candidate_skills = (
            {s.normalized_name for s in profile.skills} if profile else set()
        )

        scored: list[JobRecommendation] = []
        for job, meta in candidates:
            if job.company.lower() in excluded_companies:
                continue

            if prefs and prefs.exclude_unpaid and job.is_unpaid:
                continue

            skills_sc, matching_sk, missing_req, missing_pref = _compute_skills_score(candidate_skills, job)
            semantic_sc = _compute_semantic_score(meta)
            exp_sc, exp_concern = _compute_experience_score(profile, job)
            loc_sc, loc_match_msg, loc_concern = _compute_location_score(prefs, job)
            role_sc, role_match_msg = _compute_role_score(prefs, profile, job)
            stipend_sc, stipend_match_msg, stipend_concern = _compute_stipend_score(prefs, job)

            # Freshness small boost (up to +3 points for recently posted roles)
            now = datetime.now(timezone.utc)
            posted = job.posted_at if job.posted_at.tzinfo else job.posted_at.replace(tzinfo=timezone.utc)
            age_days = max((now - posted).days, 0)
            freshness_bonus = 3.0 if age_days <= 7 else (1.5 if age_days <= 14 else 0.0)

            fb_delta = feedback_adjustments.get(job.job_family, 0.0) + feedback_adjustments.get(f"job:{job.id}", 0.0)

            weighted = (
                weights["skills"] * skills_sc
                + weights["semantic"] * semantic_sc
                + weights["experience"] * exp_sc
                + weights["location"] * loc_sc
                + weights["role"] * role_sc
                + weights["stipend"] * stipend_sc
                + freshness_bonus
                + fb_delta
            )
            overall = round(min(max(weighted, 0.0), 100.0), 1)

            why_matches: list[str] = []
            matching_prefs: list[str] = []
            concerns: list[str] = []

            if matching_sk:
                why_matches.append(f"Strong skill alignment: {', '.join(matching_sk[:5])}.")
            if role_match_msg:
                why_matches.append(role_match_msg)
                matching_prefs.append("Preferred role")
            if loc_match_msg:
                why_matches.append(loc_match_msg)
                matching_prefs.append("Location / work mode")
            if stipend_match_msg:
                why_matches.append(stipend_match_msg)
                matching_prefs.append("Compensation")
            if exp_sc >= 85.0:
                why_matches.append(f"Experience requirement ({job.experience_level}) fits your profile.")
            if not why_matches:
                why_matches.append(f"Semantic alignment with {job.job_family} responsibilities.")

            if missing_req:
                concerns.append(f"Missing required skills: {', '.join(missing_req[:4])}.")
            if exp_concern:
                concerns.append(exp_concern)
            if loc_concern:
                concerns.append(loc_concern)
            if stipend_concern:
                concerns.append(stipend_concern)
            if job.freshness_status == "unverified":
                concerns.append("Listing status is unverified benchmark/synthetic data.")

            explanation = " ".join(why_matches[:3])
            if missing_req:
                explanation += f" Gap to address: {', '.join(missing_req[:3])}."

            scored.append(
                JobRecommendation(
                    job=serialize_job_summary(job),
                    scores=ScoreBreakdown(
                        overall_score=overall,
                        skills_match=skills_sc,
                        semantic_relevance=semantic_sc,
                        experience_compatibility=exp_sc,
                        location_preference=loc_sc,
                        role_preference=role_sc,
                        stipend_preference=stipend_sc,
                    ),
                    matching_skills=matching_sk,
                    missing_required_skills=missing_req,
                    missing_preferred_skills=missing_pref,
                    matching_preferences=matching_prefs,
                    potential_concerns=concerns,
                    why_matches=why_matches,
                    what_could_reduce_chances=concerns,
                    explanation=explanation,
                    retrieval_metadata=meta,
                    is_saved=job.id in saved_ids,
                )
            )

        scored.sort(key=lambda r: r.scores.overall_score, reverse=True)

        if apply_diversity and len(scored) > 4:
            scored = self._diversify_recommendations(scored)

        return scored[:limit] if limit else scored

    def _diversify_recommendations(self, ranked: list[JobRecommendation]) -> list[JobRecommendation]:
        """Penalize repeated identical (company, title) or overly repetitive job families in top slots."""
        selected: list[JobRecommendation] = []
        deferred: list[JobRecommendation] = []
        company_title_counts: dict[tuple[str, str], int] = defaultdict(int)
        company_counts: dict[str, int] = defaultdict(int)

        for rec in ranked:
            ct_key = (rec.job.company, rec.job.title)
            if company_title_counts[ct_key] >= 1 or company_counts[rec.job.company] >= 2:
                deferred.append(rec)
            else:
                selected.append(rec)
                company_title_counts[ct_key] += 1
                company_counts[rec.job.company] += 1

        return selected + deferred


ranking_service = PersonalizedRankingService()
