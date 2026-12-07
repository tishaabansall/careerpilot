"""JobGraph standalone service tests: auth, ingestion, 4-mode search, expiration, and evaluation."""

import os
from pathlib import Path
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient

_TMP = Path(tempfile.mkdtemp(prefix="jobgraph_test_"))
os.environ["JOBGRAPH_DATABASE_URL"] = f"sqlite+aiosqlite:///{_TMP / 'jg_test.db'}"
os.environ["JOBGRAPH_API_KEY"] = "test-jg-key"

from app.database.session import AsyncSessionLocal, init_jobgraph_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ingestion import ingest_records  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
async def setup_jg_db():
    await init_jobgraph_db()
    async with AsyncSessionLocal() as db:
        await ingest_records(
            db,
            [
                {
                    "external_id": "JG-1",
                    "title": "AI Engineer Intern",
                    "company": "Apex Neural Labs (Synthetic)",
                    "description": "Python internship involving LLMs, RAG, and FastAPI in Bangalore.",
                    "required_skills": ["Python", "LLM", "RAG", "FastAPI"],
                    "job_type": "Internship",
                    "work_mode": "Hybrid",
                    "location": "Bangalore, India",
                    "compensation_min": 50000,
                    "is_synthetic": True,
                },
                {
                    "external_id": "JG-2",
                    "title": "Expired Backend Intern",
                    "company": "Old Corp (Synthetic)",
                    "description": "Expired Python backend role.",
                    "required_skills": ["Python"],
                    "job_type": "Internship",
                    "location": "Bangalore, India",
                    "application_deadline": "2020-01-01T00:00:00+00:00",
                    "is_synthetic": True,
                },
            ],
            source="test_seed",
        )
    yield


@pytest.mark.asyncio
async def test_jobgraph_auth_and_four_search_modes():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Unauthorized without key
        unauth = await client.get("/api/v1/index/stats")
        assert unauth.status_code == 401

        hdr = {"X-API-Key": "test-jg-key"}
        stats = await client.get("/api/v1/index/stats", headers=hdr)
        assert stats.status_code == 200
        assert stats.json()["active_jobs"] == 1
        assert stats.json()["expired_jobs"] == 1

        for endpoint in ["keyword", "semantic", "hybrid", "reranked"]:
            res = await client.post(
                f"/api/v1/search/{endpoint}",
                headers=hdr,
                json={"query": "Python internship involving LLMs and RAG", "top_k": 5},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["total_results"] == 1
            assert data["results"][0]["title"] == "AI Engineer Intern"
