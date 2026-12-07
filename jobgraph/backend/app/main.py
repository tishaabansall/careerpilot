"""JobGraph standalone FastAPI application."""

from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.api.routes import router as api_router
from app.core.config import get_settings
from app.database.session import init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Standalone semantic job retrieval, indexing, and ranking engine.",
    lifespan=lifespan,
)


@app.get("/health", tags=["Observability"])
async def health() -> dict:
    return {"status": "healthy", "service": "jobgraph"}


app.include_router(api_router, prefix=settings.api_v1_prefix)
