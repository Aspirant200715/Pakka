"""Two-party approval.

One database transaction: lock the parent transaction row first, check the exact current version
and digest, insert the role's approval slot, count roles, and atomically confirm when both exist.
Exactly one CONFIRMED transition event is guaranteed by a unique event key.
"""

import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import idempotency, ratelimit
from app.api.teachback import required_done
from app.auth import Actor, current_actor, tx_actor
from app.db import get_session
from app.errors import ApiError
from app.models import ACTIVE_VERSION_STATES, Approval, AuditEvent, QuoteVersion, Readback, Transaction
from app.realtime import notify

router = APIRouter(tags=["approvals"])


class ApproveIn(BaseModel):
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    shown_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirm: bool
    consent_version: str = Field(min_length=1, max_length=40)


class ClarifyIn(BaseModel):
    field: str = Field(min_length=1, max_length=60)
    reason: str = Field(min_length=1, max_length=500)


@router.post("/versions/{version_id}/approvals")
async def approve(
    version_id: uuid.UUID,
    body: ApproveIn,
    request: Request,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    if body.confirm is not True:
        raise ApiError(422, "CONFIRM_REQUIRED", "Approval needs an explicit confirmation.")
    key = idempotency.require_key(request)
    await ratelimit.enforce(db, f"approve:{actor.actor_key}", limit=60, window_s=3600)
    req_hash = idempotency.request_hash("POST", request.url.path, body.model_dump())
    replay = await idempotency.begin(db, actor.actor_key, key, "POST", request.url.path, req_hash)
    if replay:
        return JSONResponse(replay[1], status_code=replay[0])

    tx = await db.get(Transaction, actor.tx_id, with_for_update=True)  # parent lock first
    version = await db.get(QuoteVersion, version_id)
    if version is None or version.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Version not found.")
    if tx.current_version_id != version.id or version.state not in ACTIVE_VERSION_STATES:
        existing = await db.scalar(
            select(Approval).where(Approval.version_id == version.id, Approval.role == actor.role)
        )
        if existing is None or existing.digest != body.digest:
            raise ApiError(409, "STALE_VERSION", "This quote was replaced or already settled. Reload it.")
    if body.digest != version.sha256:
        raise ApiError(
            409, "DIGEST_MISMATCH", "The quote you saw does not match the current version. Reload it."
        )
    shown = await db.scalar(
        select(Readback.id).where(
            Readback.version_id == version.id, Readback.sha256 == body.shown_content_hash
        )
    )
    if shown is None:
        raise ApiError(409, "SHOWN_CONTENT_UNKNOWN", "Open the read-back of this version before approving.")
    if not await required_done(db, tx, version.id, actor):
        raise ApiError(
            409, "TEACHBACK_REQUIRED", "Say the agreed total back first, or go through it together."
        )

    inserted = await db.scalar(
        insert(Approval)
        .values(
            tx_id=tx.id,
            version_id=version.id,
            participant_id=actor.participant_id,
            role=actor.role,
            digest=body.digest,
            shown_content_hash=body.shown_content_hash,
            consent_ref=f"approval-consent:{body.consent_version}:{actor.participant_id}",
        )
        .on_conflict_do_nothing(index_elements=["version_id", "role"])
        .returning(Approval.id)
    )
    if inserted is None:
        prior = await db.scalar(
            select(Approval).where(Approval.version_id == version.id, Approval.role == actor.role)
        )
        if prior.digest != body.digest:
            raise ApiError(409, "ALREADY_APPROVED", "You already approved a different version.")
    else:
        db.add(
            AuditEvent(
                tx_id=tx.id,
                actor_participant_id=actor.participant_id,
                role=actor.role,
                event_type="approved",
                version_id=version.id,
                event_key=f"approved:{version.id}:{actor.role}",
            )
        )

    await db.flush()
    roles = set(
        (
            await db.scalars(
                select(Approval.role).where(
                    Approval.version_id == version.id, Approval.digest == version.sha256
                )
            )
        ).all()
    )
    if roles == {"customer", "provider"}:
        if version.state != "CONFIRMED":
            version.state = "CONFIRMED"
            tx.approved_version_id = version.id
            tx.state = "CONFIRMED"
            db.add(
                AuditEvent(
                    tx_id=tx.id,
                    event_type="confirmed",
                    version_id=version.id,
                    event_key=f"confirmed:{version.id}",
                    meta={"sha256": version.sha256},
                )
            )
    elif version.state == "PROPOSED":
        version.state = "PARTIALLY_CONFIRMED"
        tx.state = "PARTIALLY_CONFIRMED"
    tx.lock_version += 1
    await db.flush()

    payload = {
        "version_id": str(version.id),
        "version_state": version.state,
        "transaction_state": tx.state,
        "approved_roles": sorted(roles),
        "approved_version_id": str(tx.approved_version_id) if tx.approved_version_id else None,
    }
    await idempotency.finish(db, actor.actor_key, key, 200, payload)
    await notify(db, tx.id, "approval_changed", version_id=version.id, role=actor.role)
    await db.commit()
    return JSONResponse(payload)


@router.post("/versions/{version_id}/clarifications", status_code=201)
async def request_clarification(
    version_id: uuid.UUID,
    body: ClarifyIn,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    """A participant asks for a change. The frozen version is never modified."""
    await ratelimit.enforce(db, f"clarify:{actor.actor_key}", limit=30, window_s=3600)
    version = await db.get(QuoteVersion, version_id)
    if version is None or version.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Version not found.")
    event = AuditEvent(
        tx_id=actor.tx_id,
        actor_participant_id=actor.participant_id,
        role=actor.role,
        event_type="clarification_requested",
        version_id=version.id,
        meta={"field": body.field, "reason": body.reason},
    )
    db.add(event)
    await notify(db, actor.tx_id, "clarification_requested", version_id=version.id)
    await db.commit()
    return {
        "id": event.id,
        "version_id": str(version.id),
        "role": actor.role,
        "field": body.field,
        "reason": body.reason,
        "created_at": event.created_at.isoformat(),
    }


@router.get("/transactions/{tx_id}/clarifications")
async def list_clarifications(
    tx_id: uuid.UUID, actor: Actor = Depends(tx_actor), db: AsyncSession = Depends(get_session)
):
    events = (
        await db.scalars(
            select(AuditEvent)
            .where(AuditEvent.tx_id == tx_id, AuditEvent.event_type == "clarification_requested")
            .order_by(AuditEvent.id)
        )
    ).all()
    return {
        "clarifications": [
            {
                "id": e.id,
                "version_id": str(e.version_id),
                "role": e.role,
                "field": e.meta.get("field"),
                "reason": e.meta.get("reason"),
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "count": len(events),
    }
