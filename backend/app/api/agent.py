"""Agent chat, persistent memory, skill-gap roadmaps, dashboard summary, and evaluation routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.graph import run_career_agent
from app.api.deps import enforce_rate_limit, get_current_user
from app.database.session import get_db
from app.evaluation.evaluator import evaluation_pipeline
from app.models.agent import AgentToolLog, Conversation, EvaluationRun, LearningRoadmap
from app.models.job import Application, Job, SavedJob
from app.models.user import User
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    ConversationDetail,
    ConversationSummary,
    EvaluationRunResponse,
    MemoryCreateRequest,
    MemoryItem,
    MemoryUpdateRequest,
    MilestoneSchema,
    MilestoneToggleRequest,
    RoadmapSchema,
    SkillGapAnalysisResponse,
    SkillGapAnalyzeRequest,
)
from app.services.auth_service import (
    compute_profile_completion,
    get_or_create_preferences,
    get_or_create_profile,
)
from app.services.memory_service import memory_service
from app.services.skill_gap_service import skill_gap_service

router = APIRouter(tags=["Agent, Memory, Roadmaps & Evaluation"])


@router.post("/agent/chat", response_model=AgentChatResponse, dependencies=[Depends(enforce_rate_limit)])
async def agent_chat(
    payload: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentChatResponse:
    return await run_career_agent(
        db=db,
        user=current_user,
        user_message=payload.message,
        conversation_id=payload.conversation_id,
    )


@router.get("/agent/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationSummary]:
    res = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    )
    return [ConversationSummary.model_validate(c) for c in res.scalars().all()]


@router.get("/agent/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetail:
    res = await db.execute(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
    )
    conv = res.scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return ConversationDetail.model_validate(conv)


@router.get("/memory", response_model=list[MemoryItem])
async def list_memories(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MemoryItem]:
    items = await memory_service.list_memories(db, current_user.id)
    return [MemoryItem.model_validate(m) for m in items]


@router.post("/memory", response_model=MemoryItem, status_code=status.HTTP_201_CREATED)
async def create_memory(
    payload: MemoryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemoryItem:
    mem = await memory_service.create_memory(
        db=db,
        user_id=current_user.id,
        category=payload.category,
        memory_key=payload.memory_key,
        content=payload.content,
        structured_value=payload.structured_value,
        is_explicit=True,
        source="user",
    )
    return MemoryItem.model_validate(mem)


@router.put("/memory/{memory_id}", response_model=MemoryItem)
async def update_memory(
    memory_id: str,
    payload: MemoryUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemoryItem:
    mem = await memory_service.update_memory(
        db=db,
        user_id=current_user.id,
        memory_id=memory_id,
        content=payload.content,
        structured_value=payload.structured_value,
    )
    return MemoryItem.model_validate(mem)


@router.delete("/memory/{memory_id}")
async def delete_memory(
    memory_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await memory_service.delete_memory(db, current_user.id, memory_id)
    return {"message": "Memory deleted."}


@router.post("/skill-gaps/analyze", response_model=SkillGapAnalysisResponse)
async def analyze_skill_gaps(
    payload: SkillGapAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SkillGapAnalysisResponse:
    return await skill_gap_service.analyze_for_job(
        db=db,
        user_id=current_user.id,
        job_id=payload.job_id,
        create_roadmap=payload.create_roadmap,
    )


@router.get("/learning-roadmaps", response_model=list[RoadmapSchema])
async def list_roadmaps(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RoadmapSchema]:
    res = await db.execute(
        select(LearningRoadmap)
        .options(selectinload(LearningRoadmap.milestones))
        .where(LearningRoadmap.user_id == current_user.id)
        .order_by(LearningRoadmap.created_at.desc())
    )
    return [RoadmapSchema.model_validate(r) for r in res.scalars().all()]


@router.patch("/learning-roadmaps/milestones/{milestone_id}", response_model=MilestoneSchema)
async def toggle_roadmap_milestone(
    milestone_id: str,
    payload: MilestoneToggleRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MilestoneSchema:
    ms = await skill_gap_service.toggle_milestone(
        db, current_user.id, milestone_id, payload.is_completed
    )
    return MilestoneSchema.model_validate(ms)


@router.get("/dashboard/summary")
async def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    profile = await get_or_create_profile(db, current_user.id)
    prefs = await get_or_create_preferences(db, current_user.id)
    completion = compute_profile_completion(current_user, profile, prefs)

    total_jobs = int((await db.execute(select(func.count(Job.id)))).scalar() or 0)
    saved_count = int(
        (await db.execute(select(func.count(SavedJob.id)).where(SavedJob.user_id == current_user.id))).scalar() or 0
    )

    apps_res = await db.execute(select(Application).where(Application.user_id == current_user.id))
    apps = list(apps_res.scalars().all())
    status_counts: dict[str, int] = {}
    for a in apps:
        status_counts[a.status] = status_counts.get(a.status, 0) + 1

    roadmaps_count = int(
        (await db.execute(select(func.count(LearningRoadmap.id)).where(LearningRoadmap.user_id == current_user.id))).scalar()
        or 0
    )

    logs_res = await db.execute(
        select(AgentToolLog)
        .where(AgentToolLog.user_id == current_user.id)
        .order_by(AgentToolLog.created_at.desc())
        .limit(8)
    )
    recent_activity = [
        {
            "id": log_item.id,
            "action": log_item.tool_name,
            "status": log_item.status,
            "latency_ms": log_item.latency_ms,
            "created_at": log_item.created_at.isoformat(),
        }
        for log_item in logs_res.scalars().all()
    ]

    return {
        "user": {
            "id": current_user.id,
            "full_name": current_user.full_name,
            "onboarding_completed": current_user.onboarding_completed,
        },
        "profile_completion_percentage": completion,
        "profile_summary": profile.summary,
        "skills_count": len(profile.skills),
        "top_skills": [s.name for s in profile.skills[:10]],
        "total_jobs_indexed": total_jobs,
        "saved_jobs_count": saved_count,
        "applications_total": len(apps),
        "applications_by_status": status_counts,
        "roadmaps_count": roadmaps_count,
        "recent_activity": recent_activity,
    }


@router.get("/evaluation/metrics", response_model=list[EvaluationRunResponse])
async def get_evaluation_metrics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EvaluationRunResponse]:
    res = await db.execute(
        select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(10)
    )
    return [EvaluationRunResponse.model_validate(r) for r in res.scalars().all()]


@router.post("/evaluation/run", response_model=EvaluationRunResponse)
async def trigger_evaluation_run(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvaluationRunResponse:
    run = await evaluation_pipeline.run_full_evaluation(db, current_user)
    return EvaluationRunResponse.model_validate(run)
