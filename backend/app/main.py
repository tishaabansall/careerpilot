"""CareerPilot AI FastAPI application entry point."""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import agent as agent_router
from app.api import auth as auth_router
from app.api import jobs as jobs_router
from app.api import resumes as resumes_router
from app.core.cache import cache_service
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger, new_request_id
from app.database.session import AsyncSessionLocal, init_db

settings = get_settings()
configure_logging(log_level=settings.log_level, json_logs=settings.log_json)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    logger.info(
        "careerpilot_started",
        env=settings.app_env,
        llm_configured=settings.is_llm_configured,
        database_dialect="postgresql" if settings.is_postgres else "sqlite",
    )
    yield
    logger.info("careerpilot_shutdown")


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Intelligent, Agentic Career Recommendation & Preparation Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    req_id = new_request_id()
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.exception("unhandled_request_error", request_id=req_id, path=request.url.path, error=str(exc))
        return JSONResponse(status_code=500, content={"detail": "Internal server error", "request_id": req_id})

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
    logger.info(
        "http_request",
        request_id=req_id,
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        latency_ms=elapsed_ms,
    )
    return response


@app.get("/health", tags=["Observability"])
async def health_check() -> dict:
    db_status = "ok"
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"error: {exc}"

    redis_status = await cache_service.ping()
    return {
        "status": "healthy" if db_status == "ok" else "degraded",
        "database": db_status,
        "cache": redis_status,
        "llm_provider": "openai" if settings.is_llm_configured else "deterministic_fallback",
        "embedding_provider": settings.embedding_provider,
    }


app.include_router(auth_router.router, prefix=settings.api_v1_prefix)
app.include_router(resumes_router.router, prefix=settings.api_v1_prefix)
app.include_router(jobs_router.router, prefix=settings.api_v1_prefix)
app.include_router(agent_router.router, prefix=settings.api_v1_prefix)
