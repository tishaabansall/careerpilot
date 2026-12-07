"""Persistent structured user memory service backed by PostgreSQL/SQLite."""

import re
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import Application, JobFeedback, SavedJob
from app.models.user import UserMemory
from app.services.auth_service import get_or_create_preferences
from app.services.taxonomy import normalize_location


class MemoryService:
    """Manages explicit preferences, career memories, behavioral signals, and conflict resolution."""

    async def list_memories(self, db: AsyncSession, user_id: str) -> list[UserMemory]:
        res = await db.execute(
            select(UserMemory)
            .where(UserMemory.user_id == user_id)
            .order_by(UserMemory.updated_at.desc())
        )
        return list(res.scalars().all())

    async def create_memory(
        self,
        db: AsyncSession,
        user_id: str,
        category: str,
        memory_key: str,
        content: str,
        structured_value: Optional[dict[str, Any]] = None,
        is_explicit: bool = True,
        confidence: float = 1.0,
        source: str = "user",
    ) -> UserMemory:
        # Resolve conflicts for explicit preference keys by updating existing matching explicit key
        if is_explicit:
            existing_res = await db.execute(
                select(UserMemory).where(
                    UserMemory.user_id == user_id,
                    UserMemory.category == category,
                    UserMemory.memory_key == memory_key,
                    UserMemory.is_explicit.is_(True),
                )
            )
            existing = existing_res.scalar_one_or_none()
            if existing is not None:
                existing.content = content
                existing.structured_value = structured_value
                existing.confidence = confidence
                existing.source = source
                await db.commit()
                await db.refresh(existing)
                return existing

        mem = UserMemory(
            user_id=user_id,
            category=category,
            memory_key=memory_key,
            content=content,
            structured_value=structured_value,
            is_explicit=is_explicit,
            confidence=confidence,
            source=source,
        )
        db.add(mem)
        await db.commit()
        await db.refresh(mem)
        return mem

    async def update_memory(
        self,
        db: AsyncSession,
        user_id: str,
        memory_id: str,
        content: Optional[str],
        structured_value: Optional[dict[str, Any]],
    ) -> UserMemory:
        res = await db.execute(
            select(UserMemory).where(UserMemory.id == memory_id, UserMemory.user_id == user_id)
        )
        mem = res.scalar_one_or_none()
        if mem is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory item not found.")
        if content is not None:
            mem.content = content
        if structured_value is not None:
            mem.structured_value = structured_value
        await db.commit()
        await db.refresh(mem)
        return mem

    async def delete_memory(self, db: AsyncSession, user_id: str, memory_id: str) -> None:
        res = await db.execute(
            select(UserMemory).where(UserMemory.id == memory_id, UserMemory.user_id == user_id)
        )
        mem = res.scalar_one_or_none()
        if mem is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory item not found.")
        await db.delete(mem)
        await db.commit()

    async def parse_and_apply_conversational_preference(
        self,
        db: AsyncSession,
        user_id: str,
        text: str,
    ) -> list[str]:
        """Extract explicit preference statements from user chat and persist safely."""
        lowered = text.lower()
        prefs = await get_or_create_preferences(db, user_id)
        updates: list[str] = []

        # 1. Unpaid internship exclusion
        if any(p in lowered for p in ["don't want unpaid", "do not want unpaid", "no unpaid", "exclude unpaid", "avoid unpaid"]):
            prefs.exclude_unpaid = True
            await self.create_memory(
                db,
                user_id,
                category="explicit_preference",
                memory_key="exclude_unpaid",
                content="User does not want unpaid internships.",
                structured_value={"exclude_unpaid": True},
                source="agent_conversation",
            )
            updates.append("Excluded unpaid internships")

        # 2. Additive role / interest statements ("also interested in NLP engineering")
        role_patterns = [
            r"(?:also\s+interested\s+in|interested\s+in|looking\s+for|prefer)\s+([a-z0-9\s\+/&-]{3,50}?)(?:\.|,|roles?|internships?|jobs?|$)",
        ]
        known_role_keywords = [
            "nlp engineering",
            "nlp engineer",
            "ai engineering",
            "ai engineer",
            "llm engineering",
            "llm engineer",
            "machine learning",
            "backend engineering",
            "backend engineer",
            "frontend engineering",
            "full stack",
            "data science",
            "devops",
        ]
        matched_roles: list[str] = []
        for kw in known_role_keywords:
            if kw in lowered and any(trigger in lowered for trigger in ["interested in", "remember", "prefer", "target", "focus on"]):
                matched_roles.append(kw.title())
        if not matched_roles:
            for pat in role_patterns:
                m = re.search(pat, lowered)
                if m and "remember" in lowered:
                    candidate_role = m.group(1).strip().title()
                    if 3 <= len(candidate_role) <= 40:
                        matched_roles.append(candidate_role)

        if matched_roles:
            existing_roles = list(prefs.preferred_roles or [])
            added = []
            for r in matched_roles:
                if r.lower() not in {er.lower() for er in existing_roles}:
                    existing_roles.append(r)
                    added.append(r)
            if added:
                prefs.preferred_roles = existing_roles
                await self.create_memory(
                    db,
                    user_id,
                    category="explicit_preference",
                    memory_key="preferred_roles_addition",
                    content=f"Added preferred roles: {', '.join(added)}",
                    structured_value={"preferred_roles": existing_roles},
                    source="agent_conversation",
                )
                updates.append(f"Added preferred roles: {', '.join(added)}")

        # 3. Minimum stipend preference ("minimum stipend 40000" or "stipend above 40,000")
        stipend_match = re.search(r"(?:stipend|salary)\s*(?:above|over|at\s+least|>=|minimum|min)?\s*(?:₹|rs\.?|inr|\$)?\s*([\d,]{4,9})", lowered)
        if stipend_match and any(w in lowered for w in ["remember", "prefer", "always", "set", "minimum", "don't want below"]):
            amount = float(stipend_match.group(1).replace(",", ""))
            prefs.min_compensation = amount
            await self.create_memory(
                db,
                user_id,
                category="explicit_preference",
                memory_key="min_compensation",
                content=f"Minimum desired compensation set to {int(amount):,}",
                structured_value={"min_compensation": amount},
                source="agent_conversation",
            )
            updates.append(f"Minimum compensation set to {int(amount):,}")

        # 4. Location preference ("prefer Bangalore", "only remote")
        if any(w in lowered for w in ["remember", "prefer", "only want"]):
            for city in ["bangalore", "bengaluru", "hyderabad", "pune", "mumbai", "delhi", "remote"]:
                if city in lowered:
                    norm_city = normalize_location(city).title()
                    if norm_city == "Remote":
                        modes = list(prefs.work_arrangements or [])
                        if "Remote" not in modes:
                            modes.append("Remote")
                            prefs.work_arrangements = modes
                            updates.append("Added Remote work preference")
                    else:
                        locs = list(prefs.preferred_locations or [])
                        if norm_city.lower() not in {loc.lower() for loc in locs}:
                            locs.append(norm_city)
                            prefs.preferred_locations = locs
                            updates.append(f"Added preferred location: {norm_city}")

        if updates:
            await db.commit()
        return updates

    async def get_full_user_memory_context(self, db: AsyncSession, user_id: str) -> dict[str, Any]:
        """Aggregate explicit preferences, stored memories, and behavioral signals."""
        prefs = await get_or_create_preferences(db, user_id)
        memories = await self.list_memories(db, user_id)

        saved_res = await db.execute(select(SavedJob.job_id).where(SavedJob.user_id == user_id))
        saved_job_ids = list(saved_res.scalars().all())

        app_res = await db.execute(select(Application).where(Application.user_id == user_id))
        applications = [{"job_id": a.job_id, "status": a.status} for a in app_res.scalars().all()]

        fb_res = await db.execute(select(JobFeedback).where(JobFeedback.user_id == user_id))
        feedbacks = [{"job_id": f.job_id, "type": f.feedback_type} for f in fb_res.scalars().all()]

        return {
            "explicit_preferences": {
                "preferred_roles": prefs.preferred_roles,
                "preferred_locations": prefs.preferred_locations,
                "work_arrangements": prefs.work_arrangements,
                "job_types": prefs.job_types,
                "min_compensation": prefs.min_compensation,
                "compensation_currency": prefs.compensation_currency,
                "preferred_industries": prefs.preferred_industries,
                "career_interests": prefs.career_interests,
                "excluded_companies": prefs.excluded_companies,
                "exclude_unpaid": prefs.exclude_unpaid,
            },
            "stored_memories": [
                {
                    "id": m.id,
                    "category": m.category,
                    "key": m.memory_key,
                    "content": m.content,
                    "is_explicit": m.is_explicit,
                }
                for m in memories[:20]
            ],
            "behavioral_signals": {
                "saved_jobs_count": len(saved_job_ids),
                "applications_count": len(applications),
                "feedback_count": len(feedbacks),
                "recent_feedback": feedbacks[-10:],
            },
        }


memory_service = MemoryService()
