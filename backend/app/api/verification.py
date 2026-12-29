"""Five server-derived checkpoints. Progress, never a trust score; computed from one DB snapshot."""

import hashlib
import json
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import Actor, now, tx_actor
from app.db import get_session
from app.errors import ApiError
from app.models import Approval, Bill, Comparison, QuoteVersion, Transaction

router = APIRouter(tags=["verification"])

LABELS = {
    "quote_captured": "Quote captured",
    "terms_evidenced": "Critical terms evidenced",
    "both_confirmed": "Both parties confirmed",
    "bill_compared": "Final bill compared",
    "discrepancies_resolved": "Discrepancies resolved",
}


def _check(cid: str, status: str, reason: str, blocking: bool = True, refs: list[str] | None = None) -> dict:
    return {
        "id": cid,
        "label": LABELS[cid],
        "status": status,
        "reason": reason,
        "blocking": blocking,
        "source_refs": refs or [],
    }


def _sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@router.get("/transactions/{tx_id}/verification")
async def verification(
    tx_id: uuid.UUID,
    version_id: uuid.UUID | None = None,
    actor: Actor = Depends(tx_actor),
    db: AsyncSession = Depends(get_session),
):
    # One consistent snapshot for every read below (auth ran in its own, now finished, transaction).
    await db.commit()
    await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
    tx = await db.get(Transaction, tx_id)
    base = {
        "approved_version_id": str(tx.approved_version_id) if tx.approved_version_id else None,
        "evaluated_at": now().isoformat(),
        "total": 5,
    }
    if tx.deleted_at is not None:
        checks = [_check(cid, "REVOKED", "This transaction was deleted.") for cid in LABELS]
        return {
            **base,
            "version_id": None,
            "bill_id": None,
            "comparison_id": None,
            "checkpoints": checks,
            "complete_count": 0,
            "overall_status": "REVOKED",
        }

    target_id = version_id or tx.current_version_id
    version = await db.get(QuoteVersion, target_id) if target_id else None
    if version_id and (version is None or version.tx_id != tx_id):
        raise ApiError(404, "NOT_FOUND", "Version not found.")

    checks: list[dict] = []
    # 1. Quote captured
    if version is not None:
        checks.append(
            _check(
                "quote_captured",
                "COMPLETE",
                f"Version {version.version_no} is frozen.",
                refs=[str(version.id)],
            )
        )
    elif tx.draft_json:
        checks.append(_check("quote_captured", "PENDING", "A draft exists but has not been frozen yet."))
    else:
        checks.append(_check("quote_captured", "NOT_AVAILABLE", "No quote has been recorded yet."))

    # 2. Critical terms evidenced
    if version is None:
        checks.append(_check("terms_evidenced", "PENDING", "Waiting for a frozen quote."))
    else:
        notes = version.annotations or {}
        ungrounded = [
            iid
            for iid, a in (notes.get("items") or {}).items()
            if not a.get("evidence") and (a.get("provenance") or {}).get("source") not in ("human", "bill")
        ]
        issues = notes.get("issues") or []
        if not issues and not ungrounded:
            checks.append(
                _check(
                    "terms_evidenced", "COMPLETE", "Every line is tied to source words or a person's entry."
                )
            )
        else:
            reason = issues[0] if issues else "Some lines have no source evidence."
            checks.append(_check("terms_evidenced", "NEEDS_REVIEW", reason, refs=ungrounded))

    # 3. Both parties confirmed (for this exact version and digest)
    roles: set[str] = set()
    if version is not None:
        roles = set(
            (
                await db.scalars(
                    select(Approval.role).where(
                        Approval.version_id == version.id, Approval.digest == version.sha256
                    )
                )
            ).all()
        )
    if version is not None and version.state == "CONFIRMED" and roles == {"customer", "provider"}:
        checks.append(
            _check("both_confirmed", "COMPLETE", "Customer and technician confirmed the same version.")
        )
    elif version is not None and version.state == "SUPERSEDED":
        checks.append(_check("both_confirmed", "STALE", "This version was replaced by a newer proposal."))
    elif version is not None:
        reason = "One of two confirmations received." if roles else "Waiting for both confirmations."
        if tx.approved_version_id and tx.approved_version_id != version.id:
            reason += " An earlier version stays agreed until this one is confirmed."
        checks.append(_check("both_confirmed", "PENDING", reason))
    else:
        checks.append(_check("both_confirmed", "PENDING", "Waiting for a frozen quote."))

    # 4 + 5. Bill compared against this approved version, and differences resolved
    bill = cmp = None
    if version is not None and version.state == "CONFIRMED":
        bill = await db.scalar(
            select(Bill).where(Bill.tx_id == tx_id, Bill.state != "FAILED").order_by(Bill.version_no.desc())
        )
        if bill is not None:
            cmp = await db.scalar(
                select(Comparison).where(Comparison.bill_id == bill.id).order_by(Comparison.created_at.desc())
            )
    if bill is None:
        checks.append(_check("bill_compared", "PENDING", "No final bill yet."))
        checks.append(_check("discrepancies_resolved", "PENDING", "Waiting for the bill comparison."))
    elif cmp is None:
        checks.append(
            _check("bill_compared", "PENDING", "The bill has not been compared yet.", refs=[str(bill.id)])
        )
        checks.append(_check("discrepancies_resolved", "PENDING", "Waiting for the bill comparison."))
    else:
        current_bill = bill.reviewed_json and cmp.results.get("bill_sha") == _sha(bill.reviewed_json)
        if cmp.approved_version_id != version.id or not current_bill:
            checks.append(
                _check(
                    "bill_compared",
                    "STALE",
                    "The comparison is for an older version or bill.",
                    refs=[str(cmp.id)],
                )
            )
            checks.append(_check("discrepancies_resolved", "PENDING", "Compare the bill again."))
        else:
            checks.append(
                _check(
                    "bill_compared",
                    "COMPLETE",
                    "The bill was compared with the agreed version.",
                    refs=[str(cmp.id)],
                )
            )
            counts = cmp.results.get("counts", {})
            if cmp.results.get("resolved"):
                checks.append(
                    _check(
                        "discrepancies_resolved",
                        "COMPLETE",
                        "Everything on the bill matches what was agreed.",
                    )
                )
            else:
                open_n = sum(v for k, v in counts.items() if k != "MATCHED")
                checks.append(
                    _check(
                        "discrepancies_resolved",
                        "NEEDS_REVIEW",
                        f"{open_n} line(s) differ from what was agreed.",
                        refs=[str(cmp.id)],
                    )
                )

    status = {c["id"]: c["status"] for c in checks}
    complete = sum(s == "COMPLETE" for s in status.values())
    if complete == 5:
        overall = "RESOLVED"
    elif status["discrepancies_resolved"] == "NEEDS_REVIEW":
        overall = "NEEDS_CLARIFICATION"
    elif status["both_confirmed"] == "COMPLETE":
        overall = "AWAITING_BILL" if bill is None else "QUOTE_CONFIRMED"
    else:
        overall = "READY_FOR_REVIEW"
    return {
        **base,
        "version_id": str(version.id) if version else None,
        "bill_id": str(bill.id) if bill else None,
        "comparison_id": str(cmp.id) if cmp else None,
        "checkpoints": checks,
        "complete_count": complete,
        "overall_status": overall,
    }
