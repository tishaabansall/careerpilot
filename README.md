# CareerPilot AI

An intelligent, agentic career recommendation and preparation platform powered by **FastAPI**, **PostgreSQL + pgvector**, **Redis**, **LangGraph**, and **React + TypeScript**.

## Architecture

```
React + TypeScript (Vite, Tailwind, TanStack Query, Recharts)
        │
        ▼
FastAPI Backend (Pydantic v2, SQLAlchemy 2.0 Async, Alembic, JWT/Argon2)
  ├── Authentication, Onboarding & Profile Service
  ├── Resume Intelligence Service (PDF extraction + Pydantic structured extraction)
  ├── Job Ingestion Pipeline (validation, deduplication, normalization, batch embeddings)
  ├── Hybrid Retrieval Engine (Dense cosine + BM25 + RRF + Cross-Encoder Reranking)
  ├── Personalized Ranking Engine (deterministic weighted scoring + explainability + diversity)
  ├── LangGraph Career Agent (13 real DB-backed tools, conditional routing, loop caps)
  ├── Persistent Memory Service (explicit preferences, career profile, behavioral signals)
  ├── Skill Gap & Learning Roadmap Service
  └── Evaluation Pipeline (Precision@K, Recall@K, MRR, NDCG@K, Agent & Resume evals)
        │
        ▼
PostgreSQL + pgvector (+ SQLite local dev fallback) · Redis (+ memory fallback)
```

## Quick Start (Local Development)

### 1. Configure Environment
```bash
cp .env.example .env
# Edit .env to set SECRET_KEY and optionally OPENAI_API_KEY
```

### 2. Backend Setup, Migrations & 5,200-Job Dataset Seeding
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python ../scripts/seed_jobs.py
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Docker Compose (PostgreSQL + pgvector + Redis)
```bash
docker compose up --build -d
docker compose exec backend python /app/scripts/seed_jobs.py
```

## Testing & Verification
```bash
# Backend tests & lint
cd backend
pytest -v
ruff check app tests

# Frontend typecheck, tests & build
cd frontend
npm run lint
npm test
npm run build
```

## Synthetic Dataset Notice
The included `scripts/generate_synthetic_jobs.py` generates **5,200 clearly labeled synthetic benchmark job listings** (`is_synthetic=True`, `source="synthetic_benchmark"`, `freshness_status="unverified"`, company names suffixed with `(Synthetic)`, no fabricated external URLs). You can ingest additional CSV/JSON/JSONL datasets via `POST /api/jobs/ingest`.
