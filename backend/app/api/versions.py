import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import idempotency, ratelimit
from app.auth import Actor, current_actor, tx_actor, tx_owner
from app.db import get_session
from app.domain import canonical
from app.domain.quote import Draft, finalize
from app.errors import ApiError
from app.models import ACTIVE_VERSION_STATES, Approval, AuditEvent, QuoteVersion, Transaction
from app.realtime import notify

router = APIRouter(tags=["versions"])


class ProposeIn(BaseModel):
    expected_current_version_id: uuid.UUID | None
    reason: str | None = Field(default=None, max_length=500)
    acknowledge_issues: bool = False


def version_view(v: QuoteVersion, tx: Transaction, approvals: list[Approval]) -> dict:
    return {
        "id": str(v.id),
        "version_no": v.version_no,
        "state": v.state,
        "sha256": v.sha256,
        "serializer_version": v.serializer_version,
        "terms": v.canonical_json,
        "annotations": v.annotations,
        "parent_id": str(v.parent_id) if v.parent_id else None,
        "reason": v.reason,
        "created_at": v.created_at.isoformat(),
        "is_current": tx.current_version_id == v.id,
        "is_approved": tx.approved_version_id == v.id,
        "approvals": [
            {"role": a.role, "confirmed_at": a.confirmed_at.isoformat()}
            for a in approvals
            if a.version_id == v.id
        ],
    }


@router.post("/transactions/{tx_id}/versions", status_code=201)
async def propose_version(
    tx_id: uuid.UUID,
    body: ProposeIn,
    request: Request,
    actor: Actor = Depends(tx_owner),
    db: AsyncSession = Depends(get_session),
):
    key = idempotency.require_key(request)
    await ratelimit.enforce(db, f"propose:{actor.actor_key}", limit=60, window_s=3600)
    req_hash = idempotency.request_hash("POST", request.url.path, body.model_dump(mode="json"))
    replay = await idempotency.begin(db, actor.actor_key, key, "POST", request.url.path, req_hash)
    if replay:
        return JSONResponse(replay[1], status_code=replay[0])

    # Parent row lock first: every version/approval write for this transaction serializes here.
    tx = await db.get(Transaction, tx_id, with_for_update=True)
    if tx.current_version_id != body.expected_current_version_id:
        raise ApiError(409, "STALE_VERSION", "A newer proposal exists. Reload before proposing again.")
    if not tx.draft_json:
        raise ApiError(409, "NO_DRAFT", "Review a draft quote before proposing it.")
    draft = finalize(Draft.model_validate(tx.draft_json["draft"]))
    if draft.issues and not body.acknowledge_issues:
        raise ApiError(
            409, "ISSUES_UNACKNOWLEDGED", "Some terms still need attention.", details={"issues": draft.issues}
        )

    terms = canonical.terms(draft)
    # Supersede the current pending proposal; an approved version keeps its CONFIRMED state.
    await db.execute(
        update(QuoteVersion)
        .where(QuoteVersion.tx_id == tx_id, QuoteVersion.state.in_(ACTIVE_VERSION_STATES))
        .values(state="SUPERSEDED")
    )
    await db.flush()
    next_no = (
        await db.scalar(select(func.max(QuoteVersion.version_no)).where(QuoteVersion.tx_id == tx_id)) or 0
    ) + 1
    version = QuoteVersion(
        tx_id=tx_id,
        version_no=next_no,
        parent_id=tx.current_version_id,
        canonical_json=terms,
        annotations=canonical.annotations(draft),
        serializer_version=canonical.SERIALIZER_VERSION,
        sha256=canonical.digest(terms),
        reason=body.reason,
        state="PROPOSED",
        created_by=actor.participant_id,
    )
    db.add(version)
    await db.flush()
    tx.current_version_id = version.id
    tx.state = "PROPOSED"
    tx.lock_version += 1
    db.add(
        AuditEvent(
            tx_id=tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="version_proposed",
            version_id=version.id,
            meta={"version_no": next_no, "sha256": version.sha256, "issues": len(draft.issues)},
        )
    )
    await db.flush()
    await db.refresh(version)
    payload = version_view(version, tx, [])
    await idempotency.finish(db, actor.actor_key, key, 201, payload)
    await notify(db, tx_id, "version_proposed", version_id=version.id)
    await db.commit()
    return JSONResponse(payload, status_code=201)


@router.get("/transactions/{tx_id}/versions")
async def list_versions(
    tx_id: uuid.UUID, actor: Actor = Depends(tx_actor), db: AsyncSession = Depends(get_session)
):
    tx = await db.get(Transaction, tx_id)
    versions = (
        await db.scalars(
            select(QuoteVersion).where(QuoteVersion.tx_id == tx_id).order_by(QuoteVersion.version_no)
        )
    ).all()
    approvals = (await db.scalars(select(Approval).where(Approval.tx_id == tx_id))).all()
    return {"versions": [version_view(v, tx, approvals) for v in versions]}


@router.get("/versions/{version_id}")
async def get_version(
    version_id: uuid.UUID, actor: Actor = Depends(current_actor), db: AsyncSession = Depends(get_session)
):
    v = await db.get(QuoteVersion, version_id)
    if v is None or v.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Version not found.")
    tx = await db.get(Transaction, v.tx_id)
    approvals = (await db.scalars(select(Approval).where(Approval.version_id == v.id))).all()
    return version_view(v, tx, approvals)
