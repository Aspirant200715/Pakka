"""Durable Postgres job leases.

A job row is the source of truth. Work is claimed with one conditional UPDATE, the lease is
committed before any network call, and only the current lease owner may write a result. If a
process dies mid-call its lease expires; because a paid request may already have run, an
expired lease with attempts > 0 becomes UNKNOWN_SUBMISSION and needs an explicit retry instead
of being silently resubmitted.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

LEASE = timedelta(seconds=90)  # longer than the 45 s Sarvam read timeout plus retries
ACTIVE = ("QUEUED", "RUNNING", "SUBMITTED")
TERMINAL = ("SUCCEEDED", "FAILED", "UNKNOWN_SUBMISSION", "CANCELLED")


def input_hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def new_owner() -> str:
    return uuid.uuid4().hex


async def claim(db: AsyncSession, job_id: uuid.UUID, owner: str) -> bool:
    """Take the lease if the job is QUEUED (expired leases become UNKNOWN_SUBMISSION first). Commits."""
    now = datetime.now(UTC)
    await mark_stale(db, job_id)
    claimed = await db.scalar(
        text(
            "UPDATE jobs SET state = 'RUNNING', lease_owner = :owner, lease_until = :until, "
            "attempts = attempts + 1, error_code = NULL, updated_at = now() "
            "WHERE id = :id AND state = 'QUEUED' RETURNING id"
        ),
        {"id": job_id, "owner": owner, "until": now + LEASE},
    )
    await db.commit()
    return claimed is not None


async def mark_stale(db: AsyncSession, job_id: uuid.UUID) -> None:
    """A RUNNING job whose lease expired had a paid call in flight: its outcome is unknown."""
    await db.execute(
        text(
            "UPDATE jobs SET state = 'UNKNOWN_SUBMISSION', error_code = 'LEASE_EXPIRED', "
            "lease_owner = NULL, lease_until = NULL, updated_at = now() "
            "WHERE id = :id AND state = 'RUNNING' AND lease_until < now()"
        ),
        {"id": job_id},
    )


async def succeed(db: AsyncSession, job_id: uuid.UUID, owner: str, result: dict) -> bool:
    """Store the result only if we still hold the lease. Does not commit (caller adds side effects)."""
    done = await db.scalar(
        text(
            "UPDATE jobs SET state = 'SUCCEEDED', result = CAST(:result AS jsonb), lease_owner = NULL, "
            "lease_until = NULL, updated_at = now() "
            "WHERE id = :id AND lease_owner = :owner AND state IN ('RUNNING', 'SUBMITTED') RETURNING id"
        ),
        {"id": job_id, "owner": owner, "result": _json(result)},
    )
    return done is not None


async def fail(db: AsyncSession, job_id: uuid.UUID, owner: str, code: str, *, unknown: bool = False) -> None:
    await db.execute(
        text(
            "UPDATE jobs SET state = :state, error_code = :code, lease_owner = NULL, lease_until = NULL, "
            "updated_at = now() WHERE id = :id AND lease_owner = :owner AND state IN ('RUNNING', 'SUBMITTED')"
        ),
        {
            "id": job_id,
            "owner": owner,
            "code": code[:64],
            "state": "UNKNOWN_SUBMISSION" if unknown else "FAILED",
        },
    )
    await db.commit()


async def requeue(db: AsyncSession, job_id: uuid.UUID, tx_id: uuid.UUID) -> bool:
    """Explicit user retry of a failed or unknown-outcome job."""
    done = await db.scalar(
        text(
            "UPDATE jobs SET state = 'QUEUED', error_code = NULL, updated_at = now() "
            "WHERE id = :id AND tx_id = :tx AND state IN ('FAILED', 'UNKNOWN_SUBMISSION') RETURNING id"
        ),
        {"id": job_id, "tx": tx_id},
    )
    await db.commit()
    return done is not None


def _json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


async def mark_submitted(db: AsyncSession, job_id: uuid.UUID, owner: str, provider_job_id: str) -> bool:
    """Record the provider's job id the moment it is known, so a restart can resume, not resubmit."""
    done = await db.scalar(
        text(
            "UPDATE jobs SET state = 'SUBMITTED', provider_job_id = :pid, lease_until = :until, "
            "next_poll_at = now(), updated_at = now() "
            "WHERE id = :id AND lease_owner = :owner AND state = 'RUNNING' RETURNING id"
        ),
        {"id": job_id, "owner": owner, "pid": provider_job_id[:200], "until": datetime.now(UTC) + LEASE},
    )
    await db.commit()
    return done is not None


async def claim_poll(db: AsyncSession, job_id: uuid.UUID, owner: str) -> bool:
    """Take over polling a SUBMITTED job whose lease is free or expired (e.g. after a restart)."""
    done = await db.scalar(
        text(
            "UPDATE jobs SET lease_owner = :owner, lease_until = :until, updated_at = now() "
            "WHERE id = :id AND state = 'SUBMITTED' "
            "AND (lease_until IS NULL OR lease_until < now()) RETURNING id"
        ),
        {"id": job_id, "owner": owner, "until": datetime.now(UTC) + LEASE},
    )
    await db.commit()
    return done is not None


async def renew(db: AsyncSession, job_id: uuid.UUID, owner: str) -> bool:
    done = await db.scalar(
        text(
            "UPDATE jobs SET lease_until = :until, next_poll_at = now(), updated_at = now() "
            "WHERE id = :id AND lease_owner = :owner AND state = 'SUBMITTED' RETURNING id"
        ),
        {"id": job_id, "owner": owner, "until": datetime.now(UTC) + LEASE},
    )
    await db.commit()
    return done is not None
