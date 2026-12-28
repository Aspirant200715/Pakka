import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.auth import Actor, now, tx_owner
from app.db import get_session
from app.domain.quote import Draft, Provenance, check_spans, finalize
from app.errors import ApiError
from app.models import AuditEvent, Evidence, Job, Transaction
from app.realtime import notify
from app.services import extraction, jobs
from app.services.runner import run_job

router = APIRouter(tags=["quotes"])


class ExtractIn(BaseModel):
    evidence_id: uuid.UUID


class ExtractOut(BaseModel):
    job_id: uuid.UUID


class DraftOut(BaseModel):
    draft: dict
    meta: dict
    lock_version: int


class SaveDraftIn(BaseModel):
    draft: dict
    expected_lock_version: int


@router.post("/transactions/{tx_id}/extractions", status_code=202, response_model=ExtractOut)
async def start_extraction(
    tx_id: uuid.UUID,
    body: ExtractIn,
    request: Request,
    background: BackgroundTasks,
    actor: Actor = Depends(tx_owner),
    db: AsyncSession = Depends(get_session),
) -> ExtractOut:
    ev = await db.get(Evidence, body.evidence_id)
    if ev is None or ev.tx_id != tx_id or ev.deleted_at is not None or ev.kind == "bill":
        raise ApiError(404, "NOT_FOUND", "Evidence not found.")
    if not ev.source_text:
        raise ApiError(
            409, "TRANSCRIPT_PENDING", "The recording has not been transcribed yet.", retryable=True
        )
    sarvam = request.app.state.sarvam
    if sarvam is None:
        raise ApiError(503, "SARVAM_NOT_CONFIGURED", "Extraction service is not configured.", retryable=True)
    await ratelimit.enforce(db, f"extract:{actor.actor_key}", limit=30, window_s=3600)

    digest = jobs.input_hash(
        ev.sha256, request.app.state.settings.sarvam_llm_model, extraction.PROMPT_VERSION
    )
    # Same evidence + model + prompt = same job: a double click never pays twice.
    job = await db.scalar(
        select(Job).where(Job.tx_id == tx_id, Job.kind == "extract", Job.input_hash == digest)
    )
    if job is None:
        job = Job(tx_id=tx_id, kind="extract", evidence_id=ev.id, input_hash=digest)
        db.add(job)
        await db.commit()
    if job.state == "QUEUED":
        background.add_task(run_job, request.app.state.sessionmaker, sarvam, job.id)
    return ExtractOut(job_id=job.id)


@router.get("/transactions/{tx_id}/draft", response_model=DraftOut)
async def get_draft(
    tx_id: uuid.UUID, actor: Actor = Depends(tx_owner), db: AsyncSession = Depends(get_session)
) -> DraftOut:
    tx = await db.get(Transaction, tx_id)
    if not tx.draft_json:
        raise ApiError(404, "NO_DRAFT", "No draft quote yet.")
    return DraftOut(draft=tx.draft_json["draft"], meta=tx.draft_json["meta"], lock_version=tx.lock_version)


@router.post("/transactions/{tx_id}/draft", response_model=DraftOut)
async def save_draft(
    tx_id: uuid.UUID,
    body: SaveDraftIn,
    actor: Actor = Depends(tx_owner),
    db: AsyncSession = Depends(get_session),
) -> DraftOut:
    try:
        incoming = Draft.model_validate(body.draft)
    except ValidationError as exc:
        fields = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors(include_input=False)]
        raise ApiError(
            422, "INVALID_DRAFT", "The quote has invalid values.", details={"fields": fields}
        ) from exc

    tx = await db.get(Transaction, tx_id, with_for_update=True)
    if tx.lock_version != body.expected_lock_version:
        raise ApiError(409, "STALE_DRAFT", "The draft changed in another window. Reload it first.")

    texts = {
        e.id: e.source_text or ""
        for e in (
            await db.scalars(select(Evidence).where(Evidence.tx_id == tx_id, Evidence.deleted_at.is_(None)))
        ).all()
    }
    try:
        check_spans(incoming, texts)
    except ValueError as exc:
        raise ApiError(422, "INVALID_EVIDENCE_SPAN", str(exc)) from exc

    previous = {i["id"]: i for i in ((tx.draft_json or {}).get("draft") or {}).get("items", [])}
    stamp = Provenance(source="human", role=actor.role, at=now())
    items = []
    for item in incoming.items:
        before = previous.get(item.id)
        unchanged = before is not None and all(
            before.get(k) == getattr(item, k) for k in ("label", "quantity", "unit_paise", "estimate")
        )
        if unchanged:
            # Keep the server's own provenance and review notes; never trust the client's copy.
            items.append(
                item.model_copy(
                    update={
                        "provenance": Provenance(**before["provenance"]),
                        "review": before.get("review", []),
                    }
                )
            )
        else:
            items.append(item.model_copy(update={"provenance": stamp, "review": []}))
    draft = finalize(incoming.model_copy(update={"items": items}))

    meta = {**(tx.draft_json or {}).get("meta", {}), "edited": True, "edited_at": stamp.at.isoformat()}
    tx.draft_json = {"draft": draft.model_dump(mode="json"), "meta": meta}
    tx.lock_version += 1
    db.add(
        AuditEvent(
            tx_id=tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="draft_saved",
            meta={"items": len(draft.items), "issues": len(draft.issues)},
        )
    )
    await notify(db, tx_id, "draft_updated")
    await db.commit()
    return DraftOut(draft=tx.draft_json["draft"], meta=meta, lock_version=tx.lock_version)
