"""Pytest fixtures providing an isolated test SQLite database and HTTPX AsyncClient."""

import os
import tempfile
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

# Configure isolated test environment BEFORE importing app modules
_TEST_DIR = Path(tempfile.mkdtemp(prefix="careerpilot_test_"))
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TEST_DIR / 'test.db'}"
os.environ["SYNC_DATABASE_URL"] = f"sqlite:///{_TEST_DIR / 'test.db'}"
os.environ["UPLOAD_DIR"] = str(_TEST_DIR / "uploads")
os.environ["ENABLE_REDIS_CACHE"] = "false"
os.environ["OPENAI_API_KEY"] = ""
os.environ["EMBEDDING_PROVIDER"] = "local_hash"
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"

from app.database.session import AsyncSessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
async def setup_test_db():
    await init_db()
    yield


@pytest.fixture
async def db_session():
    async with AsyncSessionLocal() as session:
        yield session


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
