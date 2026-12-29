"""Turn a bill comparison into a new draft proposal. Both parties must confirm it again."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import Actor, current_actor, now
from app.db import get_session
from app.domain.quote import Draft, Item, Provenance, Span, finalize
from app.errors import ApiError
from app.models import AuditEvent, Comparison, QuoteVersion, Transaction
from app.realtime import notify

router = APIRouter(tags=["revise"])


@router.post("/comparisons/{comparison_id}/revise")
async def revise_from_comparison(
    comparison_id: uuid.UUID, actor: Actor = Depends(current_actor), db: AsyncSession = Depends(get_session)
):
    """
    Draft = the approved terms, with CHANGED lines set to the billed values and EXTRA lines added.
    MISSING lines are kept (they were agreed); the owner can still edit before proposing.
    Nothing is approved here: the draft must be frozen and confirmed by both parties.
    """
    if not actor.is_owner:
        raise ApiError(
            403, "FORBIDDEN", "Only the person who started this transaction can propose a revision."
        )
    tx = await db.get(Transaction, actor.tx_id, with_for_update=True)
    cmp = await db.get(Comparison, comparison_id)
    if cmp is None or cmp.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Comparison not found.")
    version = await db.get(QuoteVersion, cmp.approved_version_id)
    terms = version.canonical_json
    stamp = Provenance(source="human", role=actor.role, at=now())
    from_bill = Provenance(source="bill", role=actor.role, at=stamp.at)
    # Unchanged lines keep the words they came from and who added them; changes are marked as from the bill.
    notes_all = version.annotations or {}
    notes = notes_all.get("items", {})

    by_id = {q["id"]: dict(q) for q in terms["items"]}
    changed: set[str] = set()
    extras: list[dict] = []
    for row in cmp.results["rows"]:
        if row["status"] == "CHANGED" and row["quote_line_id"] in by_id:
            changed.add(row["quote_line_id"])
            qty = row["billed_quantity"]
            by_id[row["quote_line_id"]].update(
                quantity=qty,
                unit_paise=row["billed_paise"] // qty,
                line_paise=row["billed_paise"] // qty * qty,
            )
        elif row["status"] in ("EXTRA", "UNKNOWN"):
            extras.append(row)
    items = [
        Item(
            id=q["id"],
            label=q["label"],
            quantity=q["quantity"],
            unit_paise=q["unit_paise"],
            line_paise=q["line_paise"],
            estimate=q["estimate"],
            evidence=[Span(**e) for e in notes.get(q["id"], {}).get("evidence", [])][:5],
            provenance=from_bill
            if q["id"] in changed
            else Provenance(**notes[q["id"]]["provenance"])
            if notes.get(q["id"], {}).get("provenance")
            else stamp,
        )
        for q in by_id.values()
    ]
    next_n = max((int(i.id[1:]) for i in items), default=0)
    for row in extras:
        next_n += 1
        qty = row["billed_quantity"] or 1
        items.append(
            Item(
                id=f"l{next_n}",
                label=row["label"][:120],
                quantity=qty,
                unit_paise=row["billed_paise"] // qty,
                line_paise=row["billed_paise"] // qty * qty,
                provenance=from_bill,
            )
        )
    draft = finalize(
        Draft(
            items=items,
            tax_paise=terms["tax_paise"],
            tax_inclusive=terms["tax_inclusive"],
            discount_paise=terms["discount_paise"],
            declared_total_paise=None,
            warranty=None
            if not terms.get("warranty")
            else {
                "value": terms["warranty"]["value"],
                "unit": terms["warranty"]["unit"],
                "scope": terms["warranty"].get("scope"),
            },
            # Keep the delivery as it was agreed, including a still unconfirmed suggestion or a heard phrase.
            delivery=None
            if not (terms.get("delivery_date") or (notes_all.get("delivery") or {}).get("source_phrase"))
            else {
                "due_date": terms.get("delivery_date"),
                "source_phrase": (notes_all.get("delivery") or {}).get("source_phrase"),
                "needs_confirmation": bool((notes_all.get("delivery") or {}).get("needs_confirmation")),
            },
        )
    )
    tx.draft_json = {
        "draft": draft.model_dump(mode="json"),
        "meta": {"edited": True, "from_comparison_id": str(cmp.id), "edited_at": stamp.at.isoformat()},
    }
    tx.lock_version += 1
    db.add(
        AuditEvent(
            tx_id=actor.tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="revision_drafted",
            version_id=version.id,
            meta={"comparison_id": str(cmp.id)},
        )
    )
    await notify(db, actor.tx_id, "draft_updated")
    await db.commit()
    return {"draft": tx.draft_json["draft"], "meta": tx.draft_json["meta"], "lock_version": tx.lock_version}
