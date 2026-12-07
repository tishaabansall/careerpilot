"""Seed the database with 5,200 synthetic jobs and batch-generated embeddings."""

import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from generate_synthetic_jobs import generate_jobs  # noqa: E402
from app.database.session import AsyncSessionLocal, init_db  # noqa: E402
from app.services.ingestion_service import RawJobRecord, ingest_job_records  # noqa: E402


async def seed_database(target_count: int = 5200) -> dict[str, int]:
    await init_db()
    data_file = ROOT / "data" / "jobs_5000.jsonl"
    if not data_file.exists():
        data_file.parent.mkdir(parents=True, exist_ok=True)
        jobs = generate_jobs(target_count)
        with data_file.open("w", encoding="utf-8") as f:
            for item in jobs:
                f.write(json.dumps(item) + "\n")

    records: list[RawJobRecord] = []
    with data_file.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(RawJobRecord(**json.loads(line)))

    async with AsyncSessionLocal() as db:
        result = await ingest_job_records(db, records, batch_size=500, generate_embeddings=True)
    return result


if __name__ == "__main__":
    summary = asyncio.run(seed_database())
    print("Seeding complete:", summary)
