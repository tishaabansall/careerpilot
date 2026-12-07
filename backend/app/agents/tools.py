"""All 13 database-backed CareerPilot AI agent tools with execution logging."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import LatencyTimer, get_logger
from app.models.agent import AgentToolLog
from app.models.job import Application, Job, SavedJob
from app.models.user import Resume, User
from app.schemas.auth import PreferencesUpdateRequest
from app.schemas.job import JobSearchFilters
from app.services.auth_service import get_or_create_profile, serialize_profile_response
from app.services.memory_service import memory_service
from app.services.ranking_service import ranking_service
from app.services.resume_service import analyze_and_sync_resume
from app.services.retrieval_service import retrieval_service
from app.services.skill_gap_service import skill_gap_service

logger = get_logger(__name__)

TOOL_LABELS: dict[str, str] = {
    "analyze_resume": "Analyzing uploaded resume",
    "search_jobs": "Searching job database with hybrid retrieval",
    "get_job_details": "Fetching full job description and requirements",
    "recommend_jobs": "Ranking personalized career opportunities",
    "update_user_preferences": "Updating persistent career preferences",
    "save_job": "Saving job to shortlist",
    "remove_saved_job": "Removing job from shortlist",
    "compare_jobs": "Comparing jobs across match dimensions",
    "analyze_skill_gap": "Analyzing skill gaps against job requirements",
    "generate_learning_plan": "Generating prioritized learning roadmap",
    "get_user_memory": "Reading your career profile and stored memory",
    "get_application_status": "Retrieving application tracker statuses",
    "update_application_status": "Updating application tracker status",
    "find_similar_jobs": "Finding similar opportunities in JobGraph",
}


class CareerAgentToolkit:
    """Executes real database, retrieval, ranking, memory, and roadmap operations for the agent."""

    def __init__(self, db: AsyncSession, user: User, conversation_id: Optional[str] = None) -> None:
        self.db = db
        self.user = user
        self.conversation_id = conversation_id

    async def execute_tool(self, tool_name: str, args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Execute a named tool, log it to agent_tool_logs, and return (result, activity_record)."""
        status_str = "success"
        error_msg: Optional[str] = None
        result: dict[str, Any] = {}

        with LatencyTimer() as timer:
            try:
                fn = getattr(self, f"tool_{tool_name}", None)
                if fn is None:
                    raise ValueError(f"Unknown tool: {tool_name}")
                result = await fn(**args)
            except Exception as exc:
                status_str = "error"
                error_msg = str(exc)
                logger.warning("agent_tool_failed", tool=tool_name, error=error_msg)
                result = {"error": error_msg}

        log_entry = AgentToolLog(
            user_id=self.user.id,
            conversation_id=self.conversation_id,
            tool_name=tool_name,
            tool_args=args,
            status=status_str,
            error_message=error_msg,
            latency_ms=timer.elapsed_ms,
        )
        self.db.add(log_entry)
        await self.db.commit()

        activity = {
            "tool_name": tool_name,
            "label": TOOL_LABELS.get(tool_name, tool_name),
            "status": status_str,
            "latency_ms": timer.elapsed_ms,
            "args_summary": args,
        }
        return result, activity

    async def tool_analyze_resume(self, resume_id: Optional[str] = None) -> dict[str, Any]:
        stmt = select(Resume).where(Resume.user_id == self.user.id)
        if resume_id:
            stmt = stmt.where(Resume.id == resume_id)
        else:
            stmt = stmt.where(Resume.is_active.is_(True))
        res = await self.db.execute(stmt.order_by(Resume.created_at.desc()))
        resume = res.scalars().first()
        if resume is None:
            return {"found": False, "message": "No uploaded resume found for this user."}
        analyzed = await analyze_and_sync_resume(self.db, self.user, resume)
        return {
            "found": True,
            "resume_id": analyzed.id,
            "filename": analyzed.filename,
            "structured_data": analyzed.structured_data,
        }

    async def tool_search_jobs(
        self,
        query: str = "",
        filters: Optional[dict[str, Any]] = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        f_dict = filters or {}
        mem_ctx = await memory_service.get_full_user_memory_context(self.db, self.user.id)
        if mem_ctx["explicit_preferences"].get("exclude_unpaid"):
            f_dict.setdefault("exclude_unpaid", True)

        search_filters = JobSearchFilters(**f_dict)
        candidates, stats = await retrieval_service.retrieve_candidates(
            self.db, query=query, filters=search_filters, candidate_pool_size=60
        )
        ranked = await ranking_service.rank_jobs(
            self.db, user_id=self.user.id, candidates=candidates, apply_diversity=True, limit=limit
        )
        return {
            "total_filtered": stats.get("total_filtered", 0),
            "retrieval_stats": stats,
            "jobs": [rec.model_dump(mode="json") for rec in ranked],
        }

    async def tool_get_job_details(self, job_id: str) -> dict[str, Any]:
        res = await self.db.execute(
            select(Job).options(selectinload(Job.skills)).where(Job.id == job_id)
        )
        job = res.scalar_one_or_none()
        if job is None:
            return {"found": False, "job_id": job_id}
        return {
            "found": True,
            "job": {
                "id": job.id,
                "title": job.title,
                "company": job.company,
                "location": job.location,
                "work_mode": job.work_mode,
                "job_type": job.job_type,
                "experience_level": job.experience_level,
                "compensation_min": job.compensation_min,
                "compensation_max": job.compensation_max,
                "compensation_currency": job.compensation_currency,
                "description": job.description,
                "responsibilities": job.responsibilities,
                "required_skills": [s.name for s in job.skills if s.requirement_type == "required"],
                "preferred_skills": [s.name for s in job.skills if s.requirement_type == "preferred"],
            },
        }

    async def tool_recommend_jobs(self, user_id: Optional[str] = None, limit: int = 5) -> dict[str, Any]:
        profile = await get_or_create_profile(self.db, self.user.id)
        mem_ctx = await memory_service.get_full_user_memory_context(self.db, self.user.id)
        prefs = mem_ctx["explicit_preferences"]

        skills_str = " ".join(s.name for s in profile.skills[:8])
        roles_str = " ".join(prefs.get("preferred_roles", []))
        interests_str = " ".join(prefs.get("career_interests", []))
        query = f"{roles_str} {interests_str} {skills_str}".strip() or "AI Machine Learning Backend Internship"

        filters = JobSearchFilters(
            exclude_unpaid=bool(prefs.get("exclude_unpaid", False)),
            job_type=prefs["job_types"][0] if len(prefs.get("job_types") or []) == 1 else None,
        )
        candidates, stats = await retrieval_service.retrieve_candidates(
            self.db, query=query, filters=filters, candidate_pool_size=80
        )
        ranked = await ranking_service.rank_jobs(
            self.db, user_id=self.user.id, candidates=candidates, apply_diversity=True, limit=limit
        )
        return {
            "query_used": query,
            "retrieval_stats": stats,
            "jobs": [rec.model_dump(mode="json") for rec in ranked],
        }

    async def tool_update_user_preferences(
        self, user_id: Optional[str] = None, preferences: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        from app.services.auth_service import update_preferences

        payload = PreferencesUpdateRequest(**(preferences or {}))
        updated = await update_preferences(self.db, self.user.id, payload, record_memory=True)
        return {
            "updated": True,
            "preferred_roles": updated.preferred_roles,
            "preferred_locations": updated.preferred_locations,
            "min_compensation": updated.min_compensation,
            "exclude_unpaid": updated.exclude_unpaid,
        }

    async def tool_save_job(self, user_id: Optional[str] = None, job_id: str = "") -> dict[str, Any]:
        job_res = await self.db.execute(select(Job).where(Job.id == job_id))
        job = job_res.scalar_one_or_none()
        if job is None:
            return {"saved": False, "error": "Job not found"}
        existing = await self.db.execute(
            select(SavedJob).where(SavedJob.user_id == self.user.id, SavedJob.job_id == job_id)
        )
        if existing.scalar_one_or_none() is None:
            self.db.add(SavedJob(user_id=self.user.id, job_id=job_id))
            await self.db.commit()
        return {"saved": True, "job_id": job.id, "title": job.title, "company": job.company}

    async def tool_remove_saved_job(self, user_id: Optional[str] = None, job_id: str = "") -> dict[str, Any]:
        existing = await self.db.execute(
            select(SavedJob).where(SavedJob.user_id == self.user.id, SavedJob.job_id == job_id)
        )
        row = existing.scalar_one_or_none()
        if row is None:
            return {"removed": False, "message": "Job was not in saved list."}
        await self.db.delete(row)
        await self.db.commit()
        return {"removed": True, "job_id": job_id}

    async def tool_compare_jobs(self, job_ids: list[str]) -> dict[str, Any]:
        if not job_ids:
            return {"compared": []}
        res = await self.db.execute(
            select(Job).options(selectinload(Job.skills), selectinload(Job.embedding)).where(Job.id.in_(job_ids[:5]))
        )
        jobs = list(res.scalars().all())
        from app.schemas.job import RetrievalMetadata

        candidates = [(j, RetrievalMetadata(dense_score=0.7)) for j in jobs]
        ranked = await ranking_service.rank_jobs(
            self.db, user_id=self.user.id, candidates=candidates, apply_diversity=False
        )
        return {
            "compared": [
                {
                    "job_id": r.job.id,
                    "title": r.job.title,
                    "company": r.job.company,
                    "location": r.job.location,
                    "work_mode": r.job.work_mode,
                    "compensation": f"{r.job.compensation_currency} {r.job.compensation_min or 'Undisclosed'}",
                    "overall_score": r.scores.overall_score,
                    "skills_match": r.scores.skills_match,
                    "matching_skills": r.matching_skills,
                    "missing_required_skills": r.missing_required_skills,
                }
                for r in ranked
            ]
        }

    async def tool_analyze_skill_gap(self, user_id: Optional[str] = None, job_id: str = "") -> dict[str, Any]:
        analysis = await skill_gap_service.analyze_for_job(
            self.db, self.user.id, job_id, create_roadmap=False
        )
        return analysis.model_dump(mode="json")

    async def tool_generate_learning_plan(self, user_id: Optional[str] = None, job_id: str = "") -> dict[str, Any]:
        analysis = await skill_gap_service.analyze_for_job(
            self.db, self.user.id, job_id, create_roadmap=True
        )
        return analysis.model_dump(mode="json")

    async def tool_get_user_memory(self, user_id: Optional[str] = None) -> dict[str, Any]:
        profile = await get_or_create_profile(self.db, self.user.id)
        from app.services.auth_service import get_or_create_preferences

        prefs = await get_or_create_preferences(self.db, self.user.id)
        prof_resp = serialize_profile_response(self.user, profile, prefs)
        mem = await memory_service.get_full_user_memory_context(self.db, self.user.id)
        return {
            "profile_summary": prof_resp.summary,
            "skills": [s.name for s in prof_resp.skills],
            "experience_level": prof_resp.experience_level,
            "memory": mem,
        }

    async def tool_get_application_status(self, user_id: Optional[str] = None) -> dict[str, Any]:
        res = await self.db.execute(
            select(Application, Job)
            .join(Job, Application.job_id == Job.id)
            .where(Application.user_id == self.user.id)
        )
        rows = res.all()
        return {
            "applications": [
                {
                    "application_id": app.id,
                    "job_id": job.id,
                    "title": job.title,
                    "company": job.company,
                    "status": app.status,
                    "updated_at": app.updated_at.isoformat(),
                }
                for app, job in rows
            ]
        }

    async def tool_update_application_status(
        self, user_id: Optional[str] = None, job_id: str = "", status: str = "Preparing"
    ) -> dict[str, Any]:
        res = await self.db.execute(
            select(Application).where(Application.user_id == self.user.id, Application.job_id == job_id)
        )
        app_row = res.scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if app_row is None:
            app_row = Application(
                user_id=self.user.id,
                job_id=job_id,
                status=status,
                history=[{"status": status, "at": now.isoformat()}],
            )
            self.db.add(app_row)
        else:
            app_row.status = status
            hist = list(app_row.history or [])
            hist.append({"status": status, "at": now.isoformat()})
            app_row.history = hist
        await self.db.commit()
        return {"updated": True, "job_id": job_id, "status": status}

    async def tool_find_similar_jobs(self, job_id: str, limit: int = 5) -> dict[str, Any]:
        res = await self.db.execute(select(Job).options(selectinload(Job.skills)).where(Job.id == job_id))
        job = res.scalar_one_or_none()
        if job is None:
            return {"found": False, "jobs": []}
        sim_query = f"{job.title} {' '.join(s.name for s in job.skills[:5])} {job.industry}"
        candidates, stats = await retrieval_service.retrieve_candidates(
            self.db, query=sim_query, filters=JobSearchFilters(), candidate_pool_size=limit + 5
        )
        filtered = [(j, m) for j, m in candidates if j.id != job_id][:limit]
        ranked = await ranking_service.rank_jobs(self.db, user_id=self.user.id, candidates=filtered, limit=limit)
        return {"source_job_id": job_id, "retrieval_stats": stats, "jobs": [r.model_dump(mode="json") for r in ranked]}
