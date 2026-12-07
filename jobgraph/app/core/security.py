"""Service-to-service API key authentication for JobGraph."""

from fastapi import Header, HTTPException, status

from app.core.config import get_settings


async def verify_service_api_key(x_api_key: str | None = Header(default=None)) -> str:
    settings = get_settings()
    if not x_api_key or x_api_key != settings.jobgraph_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing JobGraph X-API-Key.",
        )
    return x_api_key
