import hashlib
import json
import logging
import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.auth import Actor, current_actor, tx_actor
from app.db import get_session
from app.domain.compare import compare, propose_mapping
from app.errors import ApiError
from app.models import AuditEvent, Comparison, QuoteVersion, Transaction
from app.models import Bill as BillRow
from app.realtime import notify
from app.services.sarvam import SarvamClient, SarvamError

router = APIRouter(tags=["compare"])
log = logging.getLogger("pakka.compare")
PRISM_ACCEPT = 0.9


class MapIn(BaseModel):
    bill_line_id: str = Field(pattern=r"^b[0-9]{1,3}$")
    quote_line_id: str | None = Field(default=None, pattern=r"^l[0-9]{1,3}$")


class CompareIn(BaseModel):
    approved_version_id: uuid.UUID | None = None
    mappings: list[MapIn] = Field(default_factory=list, max_length=60)


def _sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


async def _load(db: AsyncSession, bill_id: uuid.UUID, actor: Actor, version_id: uuid.UUID | None):
    bill = await db.get(BillRow, bill_id)
    if bill is None or bill.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Bill not found.")
    if bill.state != "REVIEWED" or not bill.reviewed_json:
        raise ApiError(409, "BILL_NOT_REVIEWED", "Check the bill lines first, then compare.")
    version = await db.get(QuoteVersion, version_id or bill.approved_version_id)
    if version is None or version.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Quote version not found.")
    if version.state != "CONFIRMED":
        raise ApiError(409, "VERSION_NOT_APPROVED", "Compare only against a quote both of you confirmed.")
    return bill, version


async def prism_suggest(
    sarvam: SarvamClient | None, quote_items: list[dict], line: dict
) -> tuple[str | None, float] | None:
    """Ask Sarvam Prism which quoted item a bill line is. A suggestion only; never arithmetic."""
    if sarvam is None or not quote_items:
        return None
    criteria = {q["id"]: f"The same part or work as '{q['label']}'" for q in quote_items}
    criteria["none"] = "None of these; it is new or different work"
    try:
        answers = await sarvam.decide(
            {"bill_line": line["label"]},
            {
                "match": {
                    "type": "choice",
                    "instructions": "Which quoted item is this bill line?",
                    "criteria": criteria,
                }
            },
        )
    except SarvamError as e:
        log.warning("prism_failed", extra={"code": e.code})
        return None
    ans = answers.get("match") or {}
    choice, confidence = ans.get("choice"), ans.get("confidence")
    if choice not in criteria or not isinstance(confidence, (int, float)):
        return None
    return (None if choice == "none" else choice), float(confidence)


@router.get("/bills/{bill_id}/mapping")
async def suggest_mapping(
    bill_id: uuid.UUID,
    request: Request,
    approved_version_id: uuid.UUID | None = None,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    bill, version = await _load(db, bill_id, actor, approved_version_id)
    await ratelimit.enforce(db, f"mapping:{actor.actor_key}", limit=60, window_s=3600)
    quote_items, lines = version.canonical_json["items"], bill.reviewed_json["lines"]
    await db.commit()  # no transaction open during Prism calls
    proposals = propose_mapping(quote_items, lines)
    for p in proposals:
        if p["method"] == "exact" or (p["method"] == "similar" and not p["needs_review"]):
            continue
        line = next(item for item in lines if item["id"] == p["bill_line_id"])
        hint = await prism_suggest(request.app.state.sarvam, quote_items, line)
        if hint is not None:
            qid, conf = hint
            p.update(
                quote_line_id=qid, method="prism", confidence=round(conf, 3), needs_review=conf < PRISM_ACCEPT
            )
    # Two bill lines claiming one quoted item always need a person, however confident Prism was
    # (seen live: "Carbon brush" matched "motor rewinding" at 0.908).
    claims: dict[str, int] = {}
    for p in proposals:
        if p["quote_line_id"]:
            claims[p["quote_line_id"]] = claims.get(p["quote_line_id"], 0) + 1
    for p in proposals:
        if p["quote_line_id"] and claims[p["quote_line_id"]] > 1:
            p["needs_review"] = True
    return {"bill_id": str(bill.id), "approved_version_id": str(version.id), "proposals": proposals}


@router.post("/bills/{bill_id}/compare")
async def run_compare(
    bill_id: uuid.UUID,
    body: CompareIn,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    await db.get(Transaction, actor.tx_id, with_for_update=True)  # parent lock first
    bill, version = await _load(db, bill_id, actor, body.approved_version_id)
    terms, reviewed = version.canonical_json, bill.reviewed_json
    bill_ids = {line["id"] for line in reviewed["lines"]}
    quote_ids = {q["id"] for q in terms["items"]}

    given: dict[str, str | None] = {}
    for m in body.mappings:
        if m.bill_line_id not in bill_ids or (m.quote_line_id and m.quote_line_id not in quote_ids):
            raise ApiError(422, "UNKNOWN_LINE", "A mapping refers to a line that does not exist.")
        given[m.bill_line_id] = m.quote_line_id
    targets = [q for q in given.values() if q]
    if len(targets) != len(set(targets)):
        raise ApiError(422, "DUPLICATE_MAPPING", "Two bill lines cannot both be the same quoted item.")

    mapping, unresolved = dict(given), set()
    for p in propose_mapping(terms["items"], reviewed["lines"]):
        bid = p["bill_line_id"]
        if bid in given:
            continue
        if p["needs_review"]:
            unresolved.add(bid)
        else:
            mapping[bid] = p["quote_line_id"]
    taken = [q for q in mapping.values() if q]
    if len(taken) != len(set(taken)):  # a person's choice collided with an automatic one
        for bid, q in list(mapping.items()):
            if bid not in given and q and taken.count(q) > 1:
                mapping.pop(bid)
                unresolved.add(bid)

    result = compare(terms, reviewed, mapping, unresolved)
    input_hash = _sha(
        {"version": version.sha256, "bill": _sha(reviewed), "map": mapping, "open": sorted(unresolved)}
    )
    await db.execute(
        insert(Comparison)
        .values(
            tx_id=actor.tx_id,
            approved_version_id=version.id,
            bill_id=bill.id,
            results={
                **result,
                "mapping": mapping,
                "unresolved": sorted(unresolved),
                "bill_sha": _sha(reviewed),
            },
            approved_total_paise=result["approved_total_paise"],
            billed_total_paise=result["billed_total_paise"],
            delta_paise=result["delta_paise"],
            input_hash=input_hash,
        )
        .on_conflict_do_nothing(index_elements=["approved_version_id", "bill_id", "input_hash"])
    )
    cmp = await db.scalar(
        select(Comparison).where(
            Comparison.approved_version_id == version.id,
            Comparison.bill_id == bill.id,
            Comparison.input_hash == input_hash,
        )
    )
    tx = await db.get(Transaction, actor.tx_id)
    if tx.approved_version_id == version.id:
        tx.state = "RESOLVED" if result["resolved"] else "NEEDS_CLARIFICATION"
        tx.lock_version += 1
    db.add(
        AuditEvent(
            tx_id=actor.tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="bill_compared",
            version_id=version.id,
            meta={
                "comparison_id": str(cmp.id),
                "delta_paise": result["delta_paise"],
                "counts": result["counts"],
            },
        )
    )
    await notify(db, actor.tx_id, "comparison_ready", bill_id=bill.id)
    await db.commit()
    return comparison_view(cmp)


def comparison_view(c: Comparison) -> dict:
    return {
        "id": str(c.id),
        "approved_version_id": str(c.approved_version_id),
        "bill_id": str(c.bill_id),
        "created_at": c.created_at.isoformat(),
        **c.results,
    }


@router.get("/comparisons/{comparison_id}")
async def get_comparison(
    comparison_id: uuid.UUID, actor: Actor = Depends(current_actor), db: AsyncSession = Depends(get_session)
):
    c = await db.get(Comparison, comparison_id)
    if c is None or c.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Comparison not found.")
    return comparison_view(c)


@router.get("/transactions/{tx_id}/comparisons")
async def list_comparisons(
    tx_id: uuid.UUID, actor: Actor = Depends(tx_actor), db: AsyncSession = Depends(get_session)
):
    rows = (
        await db.scalars(select(Comparison).where(Comparison.tx_id == tx_id).order_by(Comparison.created_at))
    ).all()
    return {"comparisons": [comparison_view(c) for c in rows]}
