"""Run the CareerPilot evaluation pipeline against the live seeded database and print metrics."""

import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.database.session import AsyncSessionLocal, init_db  # noqa: E402
from app.evaluation.evaluator import evaluation_pipeline  # noqa: E402
from app.models.user import CandidateProfile, CandidateSkill, User, UserPreference  # noqa: E402
from app.services.taxonomy import categorize_skill, normalize_skill  # noqa: E402


async def main() -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(User).where(User.email == "benchmark@careerpilot.local"))
        user = res.scalar_one_or_none()
        if user is None:
            user = User(
                email="benchmark@careerpilot.local",
                hashed_password=hash_password("BenchmarkPass123!"),
                full_name="Benchmark Candidate",
                onboarding_completed=True,
            )
            db.add(user)
            await db.flush()
            profile = CandidateProfile(
                user_id=user.id,
                summary="B.Tech Mathematics and Computing candidate skilled in Python, SQL, FastAPI, RAG, LLM.",
                experience_years=0.5,
                experience_level="Internship",
            )
            prefs = UserPreference(
                user_id=user.id,
                preferred_roles=["AI Engineer", "Backend Engineer"],
                preferred_locations=["Bangalore", "Remote"],
                work_arrangements=["Hybrid", "Remote"],
                job_types=["Internship"],
                min_compensation=30000,
            )
            db.add_all([profile, prefs])
            await db.flush()
            for sk in ["Python", "SQL", "FastAPI", "RAG", "LLM", "NumPy", "Pandas"]:
                db.add(
                    CandidateSkill(
                        profile_id=profile.id,
                        name=sk,
                        normalized_name=normalize_skill(sk),
                        category=categorize_skill(sk),
                        proficiency="Intermediate",
                        confidence=1.0,
                        is_inferred=False,
                        source="benchmark",
                    )
                )
            await db.commit()
            await db.refresh(user)

        run = await evaluation_pipeline.run_full_evaluation(db, user, k=5)
        print(json.dumps({"run_id": run.id, "dataset": run.dataset_name, "duration_ms": run.duration_ms, "metrics": run.metrics}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
