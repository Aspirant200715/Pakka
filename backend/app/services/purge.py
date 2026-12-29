"""Deletion and retention.

Deleting a transaction revokes every link and session, cancels pending jobs and removes recordings,
transcripts, bill images, drafts, read-backs, comparison details, names and free-text notes. What
stays is a minimal non-personal tombstone: ids, states, timestamps and version digests, so a receipt
check can answer "revoked" instead of "never existed". Upstream copies at Sarvam follow Sarvam's own
retention policy; we do not claim to delete them.
"""

import asyncio
import contextlib
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings

log = logging.getLogger("pakka.purge")


async def purge_transaction(db: AsyncSession, tx_id: uuid.UUID) -> None:
    """Runs inside the caller's transaction; the caller commits."""
    p = {"tx": tx_id}
    await db.execute(
        text(
            "UPDATE transactions SET deleted_at = now(), state = 'DELETED', draft_json = NULL, "
            "lock_version = lock_version + 1, updated_at = now() WHERE id = :tx"
        ),
        p,
    )
    await db.execute(
        text(
            "UPDATE capabilities SET revoked_at = now() WHERE revoked_at IS NULL AND participant_id IN "
            "(SELECT id FROM participants WHERE transaction_id = :tx)"
        ),
        p,
    )
    await db.execute(text("UPDATE participants SET display_name = NULL WHERE transaction_id = :tx"), p)
    # Stored idempotent responses can contain quote terms; drop them for this transaction's actors.
    await db.execute(
        text(
            "DELETE FROM idempotency WHERE actor_id IN (SELECT 'cap:' || c.id::text FROM capabilities c "
            "JOIN participants pt ON pt.id = c.participant_id WHERE pt.transaction_id = :tx)"
        ),
        p,
    )
    await db.execute(
        text(
            "UPDATE jobs SET state = 'CANCELLED', result = NULL, lease_owner = NULL, lease_until = NULL "
            "WHERE tx_id = :tx AND state IN ('QUEUED', 'RUNNING', 'SUBMITTED')"
        ),
        p,
    )
    await db.execute(text("UPDATE jobs SET result = NULL WHERE tx_id = :tx"), p)
    await db.execute(
        text(
            "UPDATE evidence SET bytes = NULL, source_text = NULL, deleted_at = COALESCE(deleted_at, now()) "
            "WHERE tx_id = :tx"
        ),
        p,
    )
    await db.execute(text("UPDATE bills SET ocr_json = NULL, reviewed_json = NULL WHERE tx_id = :tx"), p)
    await db.execute(
        text("UPDATE comparisons SET results = '{\"purged\": true}'::jsonb WHERE tx_id = :tx"), p
    )
    await db.execute(text("DELETE FROM readbacks WHERE tx_id = :tx"), p)
    # Receipts stay only as revoked tombstones, so a public check says REVOKED rather than UNKNOWN.
    await db.execute(
        text("UPDATE receipts SET revoked_at = COALESCE(revoked_at, now()) WHERE tx_id = :tx"), p
    )
    await db.execute(
        text(
            "UPDATE teachback_attempts SET answer_text = NULL, normalized = NULL WHERE challenge_id IN "
            "(SELECT id FROM teachback_challenges WHERE tx_id = :tx)"
        ),
        p,
    )
    await db.execute(
        text(
            "UPDATE quote_versions SET canonical_json = '{\"purged\": true}'::jsonb, annotations = NULL, "
            "reason = NULL WHERE tx_id = :tx"
        ),
        p,
    )
    await db.execute(text("UPDATE audit_events SET metadata = '{}'::jsonb WHERE tx_id = :tx"), p)


async def apply_retention(db: AsyncSession, settings: Settings) -> dict:
    """Drop raw media after the media window and whole transactions after the record window."""
    media_cutoff = datetime.now(UTC) - timedelta(days=settings.retention_media_days)
    record_cutoff = datetime.now(UTC) - timedelta(days=settings.retention_record_days)
    media = await db.execute(
        text("UPDATE evidence SET bytes = NULL WHERE bytes IS NOT NULL AND created_at < :cutoff"),
        {"cutoff": media_cutoff},
    )
    expired = (
        await db.scalars(
            text("SELECT id FROM transactions WHERE deleted_at IS NULL AND created_at < :cutoff"),
            {"cutoff": record_cutoff},
        )
    ).all()
    for tx_id in expired:
        await purge_transaction(db, tx_id)
    await db.commit()
    return {"media_purged": media.rowcount or 0, "transactions_purged": len(expired)}


async def retention_loop(
    sm: async_sessionmaker[AsyncSession], settings: Settings, every_s: int = 6 * 3600
) -> None:
    while True:
        with contextlib.suppress(Exception):
            async with sm() as db:
                stats = await apply_retention(db, settings)
                if any(stats.values()):
                    log.info("retention_applied", extra=stats)
        await asyncio.sleep(every_s)
