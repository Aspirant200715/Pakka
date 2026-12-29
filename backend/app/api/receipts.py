"""Receipts (private, for the two people) and the public verify check behind the QR code.

A receipt is issued only after both people confirmed. Its scope is "quote confirmed", or "bill
matched" when the latest bill comparison for the confirmed version is current and resolved. The
public check shows only status, scope, version, date and a digest prefix: never names, items,
amounts, documents or any access token.
"""

import base64
import hashlib
import hmac
import io
import json
import uuid
from datetime import UTC, datetime

import qrcode
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.auth import Actor, tx_actor
from app.db import get_session
from app.domain import receipt as rc
from app.errors import ApiError
from app.models import AuditEvent, Bill, Comparison, QuoteVersion, Receipt, Transaction
from app.realtime import notify

router = APIRouter(tags=["receipts"])


class VerifyIn(BaseModel):
    check: str | None = Field(default=None, max_length=64)


def _key(request: Request) -> bytes:
    key = request.app.state.settings.receipt_hmac_key
    if key is None or not key.get_secret_value():
        raise ApiError(
            503, "RECEIPTS_NOT_CONFIGURED", "Receipts are not available right now.", retryable=True
        )
    return key.get_secret_value().encode()


def _sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _verify_url(request: Request, r: Receipt) -> str:
    base = (request.app.state.settings.frontend_url or request.headers.get("origin") or "").rstrip("/")
    return f"{base}/verify/{r.public_id}#{rc.check_code(r.signature)}"


def _qr(url: str) -> str:
    img = qrcode.make(url, box_size=6, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _view(request: Request, r: Receipt) -> dict:
    url = _verify_url(request, r)
    return {
        "id": str(r.id),
        "kind": r.kind,
        "scope": rc.SCOPE[r.kind],
        "version_id": str(r.version_id),
        "version_no": r.payload["version_no"],
        "version_sha256": r.payload["version_sha256"],
        "comparison_sha256": r.payload.get("comparison_sha256"),
        "issued_at": r.payload["issued_at"],
        "content_sha256": r.content_sha256,
        "check": rc.check_code(r.signature),
        "key_id": r.key_id,
        "verify_url": url,
        "qr": _qr(url),
        "revoked": r.revoked_at is not None,
    }


async def _resolved_comparison(
    db: AsyncSession, tx_id: uuid.UUID, version: QuoteVersion
) -> Comparison | None:
    """The latest comparison, if it is for this version and the current bill and nothing differs."""
    bill = await db.scalar(
        select(Bill).where(Bill.tx_id == tx_id, Bill.state != "FAILED").order_by(Bill.version_no.desc())
    )
    if bill is None or not bill.reviewed_json:
        return None
    cmp = await db.scalar(
        select(Comparison).where(Comparison.bill_id == bill.id).order_by(Comparison.created_at.desc())
    )
    if (
        cmp is None
        or cmp.approved_version_id != version.id
        or cmp.results.get("bill_sha") != _sha(bill.reviewed_json)
        or not cmp.results.get("resolved")
    ):
        return None
    return cmp


@router.post("/transactions/{tx_id}/receipts")
async def issue(
    tx_id: uuid.UUID,
    request: Request,
    actor: Actor = Depends(tx_actor),
    db: AsyncSession = Depends(get_session),
):
    key = _key(request)
    tx = await db.get(Transaction, tx_id, with_for_update=True)
    if tx.approved_version_id is None:
        raise ApiError(409, "NOT_CONFIRMED", "A receipt is available once both people have confirmed.")
    version = await db.get(QuoteVersion, tx.approved_version_id)
    cmp = await _resolved_comparison(db, tx_id, version)
    kind = "bill_matched" if cmp else "quote_confirmed"
    comparison_sha = cmp.input_hash if cmp else None

    existing = (
        await db.scalars(select(Receipt).where(Receipt.version_id == version.id, Receipt.kind == kind))
    ).all()
    for r in existing:
        if r.payload.get("comparison_sha256") == comparison_sha and r.revoked_at is None:
            await db.commit()
            return _view(request, r)

    public_id = rc.new_public_id()
    payload = {
        "receipt_version": 1,
        "public_id": public_id,
        "kind": kind,
        "version_no": version.version_no,
        "version_sha256": version.sha256,
        "comparison_sha256": comparison_sha,
        "issued_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "key_id": request.app.state.settings.receipt_key_id,
    }
    content, signature = rc.sign(key, payload)
    r = Receipt(
        tx_id=tx_id,
        version_id=version.id,
        kind=kind,
        public_id=public_id,
        payload=payload,
        content_sha256=content,
        signature=signature,
        key_id=payload["key_id"],
    )
    db.add(r)
    db.add(
        AuditEvent(
            tx_id=tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="receipt_issued",
            version_id=version.id,
            meta={"kind": kind},
        )
    )
    await db.flush()
    await notify(db, tx_id, "receipt_issued", kind=kind)
    await db.commit()
    return _view(request, r)


@router.get("/transactions/{tx_id}/receipts")
async def list_receipts(
    tx_id: uuid.UUID,
    request: Request,
    actor: Actor = Depends(tx_actor),
    db: AsyncSession = Depends(get_session),
):
    rows = (
        await db.scalars(select(Receipt).where(Receipt.tx_id == tx_id).order_by(Receipt.created_at.desc()))
    ).all()
    return {"receipts": [_view(request, r) for r in rows]}


@router.post("/verify/{public_id}")
async def verify(public_id: str, body: VerifyIn, request: Request, db: AsyncSession = Depends(get_session)):
    """Public. Status only: VALID, MISMATCH (changed record or wrong code), REVOKED or UNKNOWN."""
    await ratelimit.enforce(db, f"verify:{ratelimit.client_ip(request)}", limit=120, window_s=3600)
    r = await db.scalar(select(Receipt).where(Receipt.public_id == public_id[:32]))
    await db.commit()
    settings = request.app.state.settings
    if r is None or settings.receipt_hmac_key is None or r.key_id != settings.receipt_key_id:
        return {"status": "UNKNOWN"}
    tx = await db.get(Transaction, r.tx_id)
    if r.revoked_at is not None or tx is None or tx.deleted_at is not None:
        return {"status": "REVOKED"}
    key = settings.receipt_hmac_key.get_secret_value().encode()
    signed_ok = rc.verify(key, r.payload, r.content_sha256, r.signature)
    code_ok = body.check is None or hmac.compare_digest(body.check, rc.check_code(r.signature))
    if not (signed_ok and code_ok and r.payload.get("public_id") == r.public_id):
        return {"status": "MISMATCH"}
    return {
        "status": "VALID",
        "kind": r.kind,
        "scope": rc.SCOPE[r.kind],
        "version_no": r.payload["version_no"],
        "version_digest_prefix": r.payload["version_sha256"][:12],
        "issued_on": r.payload["issued_at"][:10],
        # Still genuine, but both people later confirmed a newer version of the quote.
        "superseded": tx.approved_version_id is not None and tx.approved_version_id != r.version_id,
    }
