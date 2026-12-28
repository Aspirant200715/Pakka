"""Idempotency-Key handling for costly or state-changing POSTs (blueprint p.10-11).

The key row is inserted inside the same database transaction as the mutation. A concurrent
duplicate blocks on the unique index until the first request commits, then replays its stored
response. Reusing a key with a different payload is a 409, never a silent second action.
"""

import hashlib
import json
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ApiError

TTL = timedelta(hours=24)


def require_key(request: Request) -> str:
    key = request.headers.get("idempotency-key", "").strip()
    if not 8 <= len(key) <= 128 or not key.isascii():
        raise ApiError(400, "IDEMPOTENCY_KEY_REQUIRED", "Send an Idempotency-Key header (8-128 characters).")
    return key


def request_hash(method: str, path: str, body: dict) -> str:
    payload = json.dumps([method, path, body], sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


async def begin(
    db: AsyncSession, actor_key: str, key: str, method: str, path: str, req_hash: str
) -> tuple[int, dict] | None:
    """Claim the key. Returns a stored (status, body) to replay, or None if this request should run."""
    await db.execute(
        text("DELETE FROM idempotency WHERE actor_id = :actor AND key = :key AND expires_at < now()"),
        {"actor": actor_key, "key": key},
    )
    inserted = await db.scalar(
        text(
            "INSERT INTO idempotency (actor_id, key, method, path, request_hash, expires_at) "
            "VALUES (:actor, :key, :method, :path, :hash, :exp) "
            "ON CONFLICT (actor_id, key) DO NOTHING RETURNING id"
        ),
        {
            "actor": actor_key,
            "key": key,
            "method": method,
            "path": path,
            "hash": req_hash,
            "exp": datetime.now(UTC) + TTL,
        },
    )
    if inserted is not None:
        return None
    row = (
        await db.execute(
            text(
                "SELECT request_hash, response_status, response_body, expires_at FROM idempotency "
                "WHERE actor_id = :actor AND key = :key"
            ),
            {"actor": actor_key, "key": key},
        )
    ).one()
    if row.request_hash != req_hash:
        raise ApiError(
            409, "IDEMPOTENCY_MISMATCH", "This Idempotency-Key was already used for a different request."
        )
    if row.response_status is None:
        raise ApiError(409, "IN_PROGRESS", "The same request is still being processed.", retryable=True)
    return row.response_status, row.response_body


async def finish(db: AsyncSession, actor_key: str, key: str, status: int, body: dict) -> None:
    """Store the response in the same transaction as the mutation (caller commits)."""
    await db.execute(
        text(
            "UPDATE idempotency SET response_status = :status, response_body = CAST(:body AS jsonb) "
            "WHERE actor_id = :actor AND key = :key"
        ),
        {"actor": actor_key, "key": key, "status": status, "body": json.dumps(body, default=str)},
    )
