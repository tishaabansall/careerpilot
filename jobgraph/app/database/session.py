"""Independent async SQLAlchemy 2.0 database session for JobGraph."""

from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base declarative class for JobGraph."""


def _build_engine() -> AsyncEngine:
    settings = get_settings()
    kwargs: dict[str, Any] = {"echo": False, "future": True}
    if settings.is_postgres:
        kwargs.update({"pool_size": 10, "max_overflow": 20, "pool_pre_ping": True})
    else:
        kwargs.update({"connect_args": {"check_same_thread": False}})

    engine = create_async_engine(settings.jobgraph_database_url, **kwargs)
    if not settings.is_postgres:
        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


engine: AsyncEngine = _build_engine()
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)


async def init_jobgraph_db() -> None:
    from app.models import job  # noqa: F401

    settings = get_settings()
    async with engine.begin() as conn:
        if settings.is_postgres:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
