"""Fixed-window rate limits stored in Postgres, so they hold across workers and restarts."""

from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ApiError


def client_ip(request: Request) -> str:
    # Behind Render's proxy uvicorn runs with --proxy-headers, so request.client is the real client.
    return request.client.host if request.client else "unknown"


async def enforce(db: AsyncSession, bucket: str, *, limit: int, window_s: int) -> None:
    """Count this request in `bucket`; raise 429 with Retry-After once `limit` is exceeded."""
    now = datetime.now(UTC)
    window_start = int(now.timestamp()) // window_s * window_s
    count = (
        await db.execute(
            text(
                "INSERT INTO rate_limits (bucket, window_start, count) "
                "VALUES (:bucket, to_timestamp(:ws), 1) "
                "ON CONFLICT (bucket, window_start) DO UPDATE SET count = rate_limits.count + 1 "
                "RETURNING count"
            ),
            {"bucket": bucket[:200], "ws": window_start},
        )
    ).scalar_one()
    # Commit the counter on its own so a failed request still counts.
    await db.commit()
    if count > limit:
        retry_after = max(1, window_start + window_s - int(now.timestamp()))
        raise ApiError(
            429,
            "RATE_LIMITED",
            "Too many requests. Please wait and try again.",
            retryable=True,
            headers={"Retry-After": str(retry_after)},
        )
