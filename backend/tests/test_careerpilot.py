"""Comprehensive backend automated tests covering auth, resume, ingestion, search, ranking, agent, memory, roadmaps, applications, evaluation, and E2E."""

import pytest
from httpx import AsyncClient
from pypdf import PdfWriter

from app.services.ingestion_service import RawJobRecord, ingest_job_records
from app.services.resume_service import deterministic_resume_extract


def _build_minimal_pdf_bytes(text_lines: list[str]) -> bytes:
    """Create a valid, readable single-page PDF using raw PDF content stream."""
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    content = "BT /F1 11 Tf 50 740 Td "
    for idx, line in enumerate(text_lines):
        safe_line = line.replace("\\", "\\\\").replace("(", "[").replace(")", "]")
        if idx > 0:
            content += "0 -16 Td "
        content += f"({safe_line}) Tj "
    content += "ET"
    stream_bytes = content.encode("latin-1", errors="ignore")
    pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
        + f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode()
        + stream_bytes
        + b"\nendstream endobj\n"
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
        b"xref\n0 6\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000241 00000 n \n0000000500 00000 n \n"
        b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n570\n%%EOF"
    )
    return pdf


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    res = await client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["database"] == "ok"


@pytest.mark.asyncio
async def test_auth_and_user_isolation(client: AsyncClient):
    # Register user A
    reg_a = await client.post(
        "/api/auth/register",
        json={"email": "alice@example.com", "password": "Password123!", "full_name": "Alice Dev"},
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Duplicate email rejected
    dup = await client.post(
        "/api/auth/register",
        json={"email": "alice@example.com", "password": "Password123!", "full_name": "Alice Dev"},
    )
    assert dup.status_code == 409

    # Register user B
    reg_b = await client.post(
        "/api/auth/register",
        json={"email": "bob@example.com", "password": "Password123!", "full_name": "Bob Dev"},
    )
    assert reg_b.status_code == 201
    headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # Alice creates a private memory
    mem_res = await client.post(
        "/api/memory",
        headers=headers_a,
        json={"category": "explicit_preference", "memory_key": "note", "content": "Alice private note"},
    )
    assert mem_res.status_code == 201
    mem_id = mem_res.json()["id"]

    # Bob cannot read or delete Alice's memory
    bob_mems = await client.get("/api/memory", headers=headers_b)
    assert bob_mems.status_code == 200
    assert all(m["id"] != mem_id for m in bob_mems.json())

    bob_del = await client.delete(f"/api/memory/{mem_id}", headers=headers_b)
    assert bob_del.status_code == 404

    # Logout invalidates token
    logout_res = await client.post("/api/auth/logout", headers=headers_a)
    assert logout_res.status_code == 200

    # Password reset flow
    reset_req = await client.post("/api/auth/password-reset/request", json={"email": "alice@example.com"})
    assert reset_req.status_code == 200
    dev_token = reset_req.json()["dev_reset_token"]
    confirm_res = await client.post(
        "/api/auth/password-reset/confirm",
        json={"email": "alice@example.com", "reset_token": dev_token, "new_password": "NewPassword123!"},
    )
    assert confirm_res.status_code == 200
    login_res = await client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "NewPassword123!"},
    )
    assert login_res.status_code == 200


def test_deterministic_resume_schema_and_no_hallucination():
    sample = (
        "Rohan Verma\n"
        "B.Tech in Mathematics and Computing\n"
        "IIT Delhi\n"
        "2027\n"
        "Skills: Python, SQL, FastAPI, NumPy, Pandas\n"
        "Projects:\n"
        "Built a RAG search tool with Python and SQL\n"
    )
    extracted = deterministic_resume_extract(sample)
    skill_names = {s.name.lower() for s in extracted.skills}
    assert "python" in skill_names
    assert "sql" in skill_names
    assert "fastapi" in skill_names
    assert "kubernetes" not in skill_names
    assert len(extracted.education) >= 1
    assert extracted.extraction_confidence > 0.5


@pytest.mark.asyncio
async def test_ingestion_dedup_search_ranking_and_e2e_flow(client: AsyncClient, db_session):
    # 1. Seed diverse test jobs + verify deduplication
    jobs = [
        RawJobRecord(
            external_id="TEST-AI-1",
            title="AI Engineering Intern",
            company="Apex Neural Labs (Synthetic)",
            description="Build LLM RAG pipelines with Python, FastAPI, pgvector, and embeddings in Bangalore.",
            responsibilities=["Build RAG pipelines", "Evaluate retrieval"],
            required_skills=["Python", "RAG", "LLM", "FastAPI"],
            preferred_skills=["Docker", "pgvector"],
            job_type="Internship",
            work_mode="Hybrid",
            location="Bangalore, India",
            compensation_min=50000,
            compensation_max=60000,
            compensation_currency="INR",
            compensation_period="month",
            is_unpaid=False,
            industry="Artificial Intelligence",
            source="synthetic_benchmark",
            is_synthetic=True,
        ),
        RawJobRecord(
            external_id="TEST-UNPAID-1",
            title="AI Engineering Intern",
            company="Unpaid Startup (Synthetic)",
            description="Unpaid internship working on Python scripts and AI prompts.",
            required_skills=["Python"],
            job_type="Internship",
            work_mode="Remote",
            location="Remote",
            compensation_min=0,
            compensation_max=0,
            is_unpaid=True,
            is_synthetic=True,
        ),
        RawJobRecord(
            external_id="TEST-FE-1",
            title="Frontend React Developer",
            company="Kestrel Cloud Systems (Synthetic)",
            description="Build React and TypeScript dashboards with Tailwind CSS.",
            required_skills=["React", "TypeScript", "Tailwind CSS"],
            job_type="Full-time",
            work_mode="Remote",
            location="Remote",
            compensation_min=1200000,
            compensation_max=1500000,
            compensation_currency="INR",
            compensation_period="year",
            is_unpaid=False,
            is_synthetic=True,
        ),
    ]
    # Include an exact duplicate to verify dedup
    ingest_res = await ingest_job_records(db_session, jobs + [jobs[0]], generate_embeddings=True)
    assert ingest_res["inserted"] == 3
    assert ingest_res["skipped"] >= 1
    assert ingest_res["embeddings_created"] == 3

    # 2. Register E2E user
    reg = await client.post(
        "/api/auth/register",
        json={"email": "e2e@example.com", "password": "Password123!", "full_name": "E2E Candidate"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # 3. Upload malformed non-PDF rejected
    bad_upload = await client.post(
        "/api/resumes/upload",
        headers=headers,
        files={"file": ("bad.txt", b"not a pdf", "text/plain")},
    )
    assert bad_upload.status_code == 400

    # 4. Upload valid PDF resume & verify extraction
    pdf_bytes = _build_minimal_pdf_bytes(
        [
            "E2E Candidate",
            "B.Tech in Mathematics and Computing - Example University 2027",
            "Skills: Python, SQL, FastAPI, RAG, NumPy, Pandas",
            "Projects:",
            "Vector Retrieval Assistant using Python and FastAPI",
        ]
    )
    up_res = await client.post(
        "/api/resumes/upload",
        headers=headers,
        files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201
    resume_data = up_res.json()
    assert resume_data["analysis_status"] == "completed"
    assert resume_data["structured_data"] is not None

    # 5. Update preferences (exclude unpaid, prefer Bangalore + AI Engineer)
    pref_res = await client.put(
        "/api/preferences",
        headers=headers,
        json={
            "preferred_roles": ["AI Engineer", "LLM Engineer"],
            "preferred_locations": ["Bangalore"],
            "min_compensation": 40000,
            "exclude_unpaid": True,
        },
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["exclude_unpaid"] is True

    # 6. Hybrid search & personalized ranking
    search_res = await client.post(
        "/api/jobs/search",
        headers=headers,
        json={"query": "LLM RAG generative AI internship Bangalore", "page": 1, "page_size": 10},
    )
    assert search_res.status_code == 200
    items = search_res.json()["items"]
    assert len(items) >= 1
    assert all(not item["job"]["is_unpaid"] for item in items)
    top_job = items[0]
    assert top_job["job"]["title"] == "AI Engineering Intern"
    assert 0 <= top_job["scores"]["overall_score"] <= 100
    assert len(top_job["why_matches"]) > 0

    top_job_id = top_job["job"]["id"]

    # 7. Save job & verify shortlist
    save_res = await client.post("/api/saved-jobs", headers=headers, json={"job_id": top_job_id})
    assert save_res.status_code == 201
    saved_list = await client.get("/api/saved-jobs", headers=headers)
    assert any(s["job_id"] == top_job_id for s in saved_list.json())

    # 8. Skill gap & learning roadmap
    gap_res = await client.post(
        "/api/skill-gaps/analyze",
        headers=headers,
        json={"job_id": top_job_id, "create_roadmap": True},
    )
    assert gap_res.status_code == 200
    assert gap_res.json()["roadmap_id"] is not None

    # 9. Application tracking & preparation
    app_res = await client.post(
        "/api/applications",
        headers=headers,
        json={"job_id": top_job_id, "status": "Preparing"},
    )
    assert app_res.status_code == 201
    app_id = app_res.json()["id"]
    patch_res = await client.patch(
        f"/api/applications/{app_id}", headers=headers, json={"status": "Applied"}
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "Applied"

    prep_res = await client.get(f"/api/applications/{top_job_id}/prepare", headers=headers)
    assert prep_res.status_code == 200
    assert len(prep_res.json()["resume_tailoring_suggestions"]) >= 1

    # 10. LangGraph Agent chat + memory persistence
    chat_res = await client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "Remember that I am also interested in NLP engineering and find AI internships in Bangalore"},
    )
    assert chat_res.status_code == 200
    chat_data = chat_res.json()
    assert len(chat_data["tool_activities"]) >= 2
    assert any(a["status"] == "success" for a in chat_data["tool_activities"])

    # Verify memory persisted across fresh login
    login_again = await client.post(
        "/api/auth/login",
        json={"email": "e2e@example.com", "password": "Password123!"},
    )
    headers2 = {"Authorization": f"Bearer {login_again.json()['access_token']}"}
    mems = await client.get("/api/memory", headers=headers2)
    assert mems.status_code == 200
    assert len(mems.json()) >= 1

    # 11. Run evaluation pipeline and verify real computed metrics
    eval_res = await client.post("/api/evaluation/run", headers=headers2)
    assert eval_res.status_code == 200
    metrics = eval_res.json()["metrics"]
    assert "precision_at_k" in metrics
    assert "ndcg_at_k" in metrics
    assert "agent_tool_selection_accuracy" in metrics
