"""Skill-gap analysis, prioritized learning roadmaps, and application preparation service."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.agent import LearningMilestone, LearningRoadmap
from app.models.job import Job
from app.schemas.agent import SkillGapAnalysisResponse, SkillGapItem
from app.schemas.job import ApplicationPrepResponse
from app.services.auth_service import get_or_create_profile
from app.services.taxonomy import normalize_skill, skills_are_related

SKILL_GUIDES: dict[str, dict] = {
    "rag": {
        "hours": 16,
        "prerequisites": ["Python", "Embeddings"],
        "why": "Core pattern for grounding LLM responses in private or domain-specific job/document corpora.",
        "exercises": [
            "Chunk 50 technical PDFs and compare chunk sizes (300 vs 800 tokens) on recall.",
            "Implement Reciprocal Rank Fusion combining vector search and BM25.",
        ],
        "project": "Build a citation-backed Q&A assistant over technical documentation using pgvector.",
    },
    "langchain": {
        "hours": 12,
        "prerequisites": ["Python", "REST API"],
        "why": "Widely used orchestration and structured-output abstraction in LLM engineering roles.",
        "exercises": [
            "Build a Pydantic-validated extraction chain with retry handling.",
            "Wrap two deterministic Python functions as agent tools.",
        ],
        "project": "Create a structured job-description analyzer using LangChain structured outputs.",
    },
    "langgraph": {
        "hours": 14,
        "prerequisites": ["Python", "LangChain"],
        "why": "Enables stateful, cyclic, inspectable multi-step agent workflows with conditional routing.",
        "exercises": [
            "Design a typed AgentState graph with tool routing and iteration caps.",
            "Add graceful tool error-recovery edges.",
        ],
        "project": "Build a multi-tool research and comparison agent with persistent state.",
    },
    "docker": {
        "hours": 10,
        "prerequisites": ["Linux basics", "CLI"],
        "why": "Standard packaging and reproducible deployment unit across backend and ML teams.",
        "exercises": [
            "Write a multi-stage Dockerfile for a FastAPI + React service.",
            "Compose FastAPI, PostgreSQL (pgvector), and Redis via docker-compose.yml.",
        ],
        "project": "Containerize a full-stack API with health checks and non-root user.",
    },
    "fastapi": {
        "hours": 12,
        "prerequisites": ["Python", "HTTP/REST"],
        "why": "High-performance async Python framework standard for AI backends and microservices.",
        "exercises": [
            "Build async CRUD endpoints with Pydantic v2 schemas and dependency injection.",
            "Write pytest integration tests using httpx AsyncClient.",
        ],
        "project": "Ship a documented REST API with JWT authentication and SQLAlchemy 2.0.",
    },
    "postgresql": {
        "hours": 14,
        "prerequisites": ["SQL"],
        "why": "Production relational database supporting full-text search, indexing, and pgvector.",
        "exercises": [
            "Design normalized tables with foreign keys, composite indexes, and Alembic migrations.",
            "Run EXPLAIN ANALYZE on filtered search queries.",
        ],
        "project": "Implement hybrid full-text + vector similarity search in PostgreSQL + pgvector.",
    },
    "pytorch": {
        "hours": 24,
        "prerequisites": ["Python", "NumPy", "Linear Algebra"],
        "why": "Primary deep learning framework for training, fine-tuning, and evaluating neural models.",
        "exercises": [
            "Implement a custom Dataset/DataLoader and training loop with validation metrics.",
            "Fine-tune a pretrained text classifier on a small benchmark.",
        ],
        "project": "Train and evaluate a job-title classification or bi-encoder similarity model.",
    },
}


def _guide_for_skill(skill_name: str) -> dict:
    norm = normalize_skill(skill_name)
    if norm in SKILL_GUIDES:
        return SKILL_GUIDES[norm]
    return {
        "hours": 10,
        "prerequisites": ["Core programming fundamentals"],
        "why": f"{skill_name} is explicitly requested in the target role's technical stack.",
        "exercises": [
            f"Complete a focused mini-project applying {skill_name} end-to-end.",
            f"Write unit tests and document tradeoffs for your {skill_name} implementation.",
        ],
        "project": f"Build a small portfolio module demonstrating practical {skill_name} proficiency.",
    }


class SkillGapService:
    """Computes deterministic skill gaps, creates roadmaps, and prepares job applications."""

    async def analyze_for_job(
        self,
        db: AsyncSession,
        user_id: str,
        job_id: str,
        create_roadmap: bool = True,
    ) -> SkillGapAnalysisResponse:
        job_res = await db.execute(
            select(Job).options(selectinload(Job.skills)).where(Job.id == job_id)
        )
        job = job_res.scalar_one_or_none()
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

        profile = await get_or_create_profile(db, user_id)
        cand_skills = {s.normalized_name for s in profile.skills}

        matching: list[str] = []
        missing_req: list[SkillGapItem] = []
        missing_pref: list[SkillGapItem] = []

        for sk in job.skills:
            if sk.normalized_name in cand_skills or any(
                skills_are_related(cs, sk.normalized_name) for cs in cand_skills
            ):
                matching.append(sk.name)
                continue

            guide = _guide_for_skill(sk.name)
            if sk.requirement_type == "required":
                tier = "immediate" if len(missing_req) < 2 else "short_term"
                missing_req.append(
                    SkillGapItem(
                        skill_name=sk.name,
                        requirement_type="required",
                        priority_tier=tier,
                        importance_score=0.95 if tier == "immediate" else 0.8,
                        estimated_hours=guide["hours"],
                        why_it_matters=guide["why"],
                        prerequisites=guide["prerequisites"],
                        practical_exercises=guide["exercises"],
                        project_suggestion=guide["project"],
                    )
                )
            else:
                tier = "medium_term" if len(missing_pref) < 2 else "optional_advanced"
                missing_pref.append(
                    SkillGapItem(
                        skill_name=sk.name,
                        requirement_type="preferred",
                        priority_tier=tier,
                        importance_score=0.55 if tier == "medium_term" else 0.35,
                        estimated_hours=guide["hours"],
                        why_it_matters=guide["why"],
                        prerequisites=guide["prerequisites"],
                        practical_exercises=guide["exercises"],
                        project_suggestion=guide["project"],
                    )
                )

        total_reqs = max(len([s for s in job.skills if s.requirement_type == "required"]), 1)
        matched_reqs = total_reqs - len(missing_req)
        readiness = round(min(max((matched_reqs / total_reqs) * 100.0, 0.0), 100.0), 1)

        roadmap_id: Optional[str] = None
        if create_roadmap:
            all_gaps = missing_req + missing_pref
            roadmap = LearningRoadmap(
                user_id=user_id,
                job_id=job.id,
                title=f"Roadmap for {job.title} at {job.company}",
                target_role=job.title,
                readiness_score=readiness,
                summary=(
                    f"Matched {len(matching)} skills; {len(missing_req)} required and "
                    f"{len(missing_pref)} preferred skills prioritized."
                ),
            )
            db.add(roadmap)
            await db.flush()

            for idx, gap in enumerate(all_gaps, start=1):
                db.add(
                    LearningMilestone(
                        roadmap_id=roadmap.id,
                        skill_name=gap.skill_name,
                        priority_tier=gap.priority_tier,
                        sequence_order=idx,
                        why_it_matters=gap.why_it_matters,
                        prerequisites=gap.prerequisites,
                        practical_exercises=gap.practical_exercises,
                        project_suggestion=gap.project_suggestion,
                        estimated_hours=gap.estimated_hours,
                    )
                )
            await db.commit()
            roadmap_id = roadmap.id

        return SkillGapAnalysisResponse(
            job_id=job.id,
            job_title=job.title,
            company=job.company,
            readiness_score=readiness,
            matching_skills=matching,
            missing_required=missing_req,
            missing_preferred=missing_pref,
            roadmap_id=roadmap_id,
        )

    async def toggle_milestone(
        self,
        db: AsyncSession,
        user_id: str,
        milestone_id: str,
        is_completed: bool,
    ) -> LearningMilestone:
        res = await db.execute(
            select(LearningMilestone)
            .join(LearningRoadmap)
            .where(LearningMilestone.id == milestone_id, LearningRoadmap.user_id == user_id)
        )
        ms = res.scalar_one_or_none()
        if ms is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Milestone not found.")
        ms.is_completed = is_completed
        ms.completed_at = datetime.now(timezone.utc) if is_completed else None
        await db.commit()
        await db.refresh(ms)
        return ms

    async def prepare_application(
        self,
        db: AsyncSession,
        user_id: str,
        job_id: str,
    ) -> ApplicationPrepResponse:
        gap = await self.analyze_for_job(db, user_id, job_id, create_roadmap=False)
        profile = await get_or_create_profile(db, user_id)

        job_res = await db.execute(select(Job).options(selectinload(Job.skills)).where(Job.id == job_id))
        job = job_res.scalar_one()

        job_skill_norms = {sk.normalized_name for sk in job.skills}
        relevant_projects: list[dict] = []
        for proj in profile.projects:
            techs = [t for t in (proj.technologies or []) if normalize_skill(t) in job_skill_norms]
            relevant_projects.append(
                {
                    "title": proj.title,
                    "description": proj.description,
                    "matching_technologies": techs or proj.technologies,
                }
            )

        missing_names = [g.skill_name for g in gap.missing_required + gap.missing_preferred]
        interview_topics = [
            f"Deep dive on {sk} architecture and tradeoffs" for sk in gap.matching_skills[:3]
        ] + [
            f"Foundational understanding of {sk}" for sk in missing_names[:2]
        ]

        tailoring = []
        if gap.matching_skills:
            tailoring.append(
                {
                    "section": "Skills & Summary",
                    "suggestion": f"Move {', '.join(gap.matching_skills[:4])} to the top of your technical skills section.",
                    "requires_approval": True,
                    "factual_basis": "Based strictly on skills already present in your profile.",
                }
            )
        if relevant_projects:
            tailoring.append(
                {
                    "section": "Projects",
                    "suggestion": f"Highlight '{relevant_projects[0]['title']}' first and quantify latency, accuracy, or scale metrics you actually measured.",
                    "requires_approval": True,
                    "factual_basis": "Refers to your existing saved project without adding unverified claims.",
                }
            )
        if gap.missing_required:
            tailoring.append(
                {
                    "section": "Preparation Note",
                    "suggestion": f"Do NOT claim {gap.missing_required[0].skill_name} on your resume until you complete a hands-on exercise.",
                    "requires_approval": True,
                    "factual_basis": "Integrity guard against fabricating missing skills.",
                }
            )

        return ApplicationPrepResponse(
            job_id=job.id,
            job_title=job.title,
            company=job.company,
            readiness_score=gap.readiness_score,
            matching_skills=gap.matching_skills,
            missing_skills=missing_names,
            relevant_projects=relevant_projects,
            skills_to_emphasize=gap.matching_skills[:6],
            potential_interview_topics=interview_topics or ["Data structures, debugging, and system design basics"],
            technical_prep_checklist=[
                f"Review core concepts and pitfalls in {', '.join(gap.matching_skills[:3]) or job.job_family}",
                "Prepare a 2-minute walkthrough of your strongest technical project",
                "Practice 3 medium-difficulty coding & debugging problems in Python/SQL",
            ],
            behavioral_questions=[
                "Tell me about a technical tradeoff you made in a project and why.",
                "Describe a bug or failure mode you diagnosed systematically.",
                f"Why are you interested in {job.title} work at {job.company}?",
            ],
            application_checklist=[
                "Review extracted resume profile for accuracy before exporting",
                "Verify location, work mode, and compensation expectations",
                "Approve or decline suggested resume emphasis edits",
                "Log application date and set follow-up reminder in Application Tracker",
            ],
            resume_tailoring_suggestions=tailoring,
        )


skill_gap_service = SkillGapService()
