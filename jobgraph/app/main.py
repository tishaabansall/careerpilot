"""JobGraph Search Engine FastAPI entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1 import router as v1_router
from app.core.config import get_settings
from app.database.session import init_jobgraph_db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_jobgraph_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Independent Job Ingestion, Indexing, Hybrid Search & Reranking Service",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy", "service": "jobgraph"}


app.include_router(v1_router)
