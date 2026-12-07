"""Dedicated HTTP client for communicating with the independent JobGraph search service."""

import asyncio
import time
from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.job import JobSearchFilters, RetrievalMetadata

logger = get_logger(__name__)

METHOD_ENDPOINTS = {
    "keyword": "/api/v1/search/keyword",
    "semantic": "/api/v1/search/semantic",
    "hybrid": "/api/v1/search/hybrid",
    "hybrid_reranked": "/api/v1/search/reranked",
}


class JobGraphUnavailableError(Exception):
    """Raised when JobGraph is unreachable, times out, or its circuit breaker is open."""


class JobGraphClient:
    """Service-to-service client with X-API-Key auth, retries, and circuit breaker."""

    def __init__(self) -> None:
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

    def _is_circuit_open(self) -> bool:
        if self._consecutive_failures >= 3 and time.time() < self._circuit_open_until:
            return True
        if time.time() >= self._circuit_open_until:
            self._consecutive_failures = 0
        return False

    def _record_success(self) -> None:
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

    def _record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= 3:
            self._circuit_open_until = time.time() + 30.0
            logger.warning("jobgraph_circuit_breaker_opened", cooldown_seconds=30)

    async def _request(self, method: str, path: str, json_body: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        settings = get_settings()
        if not settings.jobgraph_enabled:
            raise JobGraphUnavailableError("JobGraph integration is disabled via JOBGRAPH_ENABLED=false.")
        if self._is_circuit_open():
            raise JobGraphUnavailableError("JobGraph circuit breaker is open.")

        url = f"{settings.jobgraph_base_url.rstrip('/')}{path}"
        headers = {"X-API-Key": settings.jobgraph_api_key}
        last_exc: Optional[Exception] = None

        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=settings.jobgraph_timeout) as client:
                    resp = await client.request(method, url, headers=headers, json=json_body)
                    resp.raise_for_status()
                    self._record_success()
                    return resp.json()
            except Exception as exc:
                last_exc = exc
                if attempt == 0:
                    await asyncio.sleep(0.2)

        self._record_failure()
        logger.warning("jobgraph_request_failed", path=path, error=str(last_exc))
        raise JobGraphUnavailableError(str(last_exc))

    async def search(
        self,
        query: str,
        filters: JobSearchFilters,
        retrieval_method: str = "hybrid_reranked",
        top_k: int = 40,
        page: int = 1,
        page_size: int = 40,
    ) -> dict[str, Any]:
        endpoint = METHOD_ENDPOINTS.get(retrieval_method, "/api/v1/search/reranked")
        jg_filters = {
            "locations": [filters.location] if filters.location else [],
            "employment_type": [filters.job_type] if filters.job_type else [],
            "work_modes": [filters.work_mode] if filters.work_mode else [],
            "min_stipend": filters.min_compensation,
            "experience_level": filters.experience_level,
            "required_skills": filters.required_skills,
            "industry": filters.industry,
            "company": filters.company,
            "exclude_unpaid": filters.exclude_unpaid,
            "posted_within_days": filters.posted_within_days,
        }
        return await self._request(
            "POST",
            endpoint,
            json_body={
                "query": query,
                "filters": jg_filters,
                "retrieval_method": retrieval_method if retrieval_method in METHOD_ENDPOINTS else "hybrid_reranked",
                "top_k": top_k,
                "page": page,
                "page_size": page_size,
            },
        )

    async def get_job(self, job_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/jobs/{job_id}")

    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/index/health")

    @staticmethod
    def to_retrieval_metadata(jg_meta: dict[str, Any], latency_ms: float) -> RetrievalMetadata:
        return RetrievalMetadata(
            dense_score=float(jg_meta.get("semantic_score", 0.0)),
            dense_rank=jg_meta.get("semantic_rank"),
            sparse_score=float(jg_meta.get("keyword_score", 0.0)),
            sparse_rank=jg_meta.get("keyword_rank"),
            rrf_score=float(jg_meta.get("rrf_score", 0.0)),
            rerank_score=jg_meta.get("reranker_score"),
            latency_ms=latency_ms,
        )


jobgraph_client = JobGraphClient()
