"""Generic job runner: claim lease -> load inputs -> call Sarvam (no DB transaction open) -> store.

Handlers are small and kind-specific; the lease and unknown-outcome rules live in one place.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Evidence, Job, Transaction
from app.realtime import notify
from app.services import extraction, jobs
from app.services.media import AUDIO_TYPES
from app.services.sarvam import SarvamClient, SarvamError

log = logging.getLogger("pakka.jobs")


@dataclass
class Handler:
    load: Callable[[AsyncSession, Job], Awaitable[Any]]
    call: Callable[[SarvamClient, Any], Awaitable[dict]]
    apply: Callable[[AsyncSession, Job, dict], Awaitable[None]]


# ---- stt ----------------------------------------------------------------------------------


async def _stt_load(db: AsyncSession, job: Job):
    ev = await db.get(Evidence, job.evidence_id)
    return ev.id, ev.content or b"", ev.mime, ev.language


async def _stt_call(sarvam: SarvamClient, ctx) -> dict:
    evidence_id, audio, mime, language = ctx
    ext = next((e for m, e in AUDIO_TYPES.values() if m == mime), "webm")
    t = await sarvam.transcribe(
        audio, filename=f"evidence.{ext}", mime=mime, language=language, mode="codemix"
    )
    return {
        "evidence_id": str(evidence_id),
        "transcript": t.text,
        "language_code": t.language_code,
        "provider_request_id": t.request_id,
    }


async def _stt_apply(db: AsyncSession, job: Job, result: dict) -> None:
    ev = await db.get(Evidence, job.evidence_id)
    # The original transcript is written once and never overwritten by later edits.
    if ev.source_text is None:
        ev.source_text = result["transcript"]
        ev.language = ev.language or result["language_code"]


# ---- extract ------------------------------------------------------------------------------


async def _extract_load(db: AsyncSession, job: Job):
    ev = await db.get(Evidence, job.evidence_id)
    return ev.id, ev.source_text or "", ev.created_at


# A cut-off or malformed reply is usually the model looping; at temperature 0 the same request loops
# the same way, so the one retry samples slightly differently.
_EXTRACT_RETRY_CODES = {"SARVAM_TRUNCATED", "SARVAM_BAD_JSON"}


async def _extract_call(sarvam: SarvamClient, ctx) -> dict:
    evidence_id, text, spoken_at = ctx
    msgs = extraction.messages(text)
    try:
        raw = await sarvam.chat_json(msgs, schema_name="repair_quote", schema=extraction.LLM_SCHEMA)
    except SarvamError as exc:
        if exc.code not in _EXTRACT_RETRY_CODES:
            raise
        raw = await sarvam.chat_json(
            msgs, schema_name="repair_quote", schema=extraction.LLM_SCHEMA, temperature=0.3
        )
    try:
        draft = extraction.build_draft(raw, evidence_id=evidence_id, text=text, spoken_at=spoken_at)
    except ValueError as exc:
        raise SarvamError("EXTRACTION_EMPTY", str(exc)[:200]) from exc
    return {
        "evidence_id": str(evidence_id),
        "draft": draft.model_dump(mode="json"),
        "prompt_version": extraction.PROMPT_VERSION,
        "model": sarvam.settings.sarvam_llm_model,
    }


async def _extract_apply(db: AsyncSession, job: Job, result: dict) -> None:
    tx = await db.get(Transaction, job.tx_id, with_for_update=True)
    meta = (tx.draft_json or {}).get("meta", {})
    # Never clobber a draft the owner has edited; the suggestion stays available in the job result.
    if tx.draft_json is None or not meta.get("edited"):
        tx.draft_json = {
            "draft": result["draft"],
            "meta": {
                "edited": False,
                "extract_job_id": str(job.id),
                "evidence_id": result["evidence_id"],
                "prompt_version": result["prompt_version"],
                "model": result["model"],
            },
        }
        tx.lock_version += 1


HANDLERS = {
    "stt": Handler(_stt_load, _stt_call, _stt_apply),
    "extract": Handler(_extract_load, _extract_call, _extract_apply),
}


async def run_job(
    sessionmaker: async_sessionmaker[AsyncSession], sarvam: SarvamClient, job_id: uuid.UUID
) -> None:
    """Safe to call repeatedly and concurrently: only the lease winner does any work."""
    owner = jobs.new_owner()
    async with sessionmaker() as db:
        if not await jobs.claim(db, job_id, owner):
            return
        job = await db.get(Job, job_id)
        handler = HANDLERS.get(job.kind)
        if handler is None:
            await jobs.fail(db, job_id, owner, "UNSUPPORTED_JOB")
            return
        ctx = await handler.load(db, job)
        await db.commit()  # no transaction stays open during the Sarvam call

    try:
        result = await handler.call(sarvam, ctx)
    except SarvamError as e:
        async with sessionmaker() as db:
            await jobs.fail(db, job_id, owner, e.code, unknown=e.outcome_unknown)
            await _announce(db, job)
        log.warning("job_failed", extra={"job_id": str(job_id), "kind": job.kind, "code": e.code})
        return
    except Exception:
        # A paid call may have run before our own code failed: unknown outcome, explicit retry only.
        log.exception("job_crashed", extra={"job_id": str(job_id), "kind": job.kind})
        async with sessionmaker() as db:
            await jobs.fail(db, job_id, owner, "INTERNAL_ERROR", unknown=True)
            await _announce(db, job)
        return

    try:
        async with sessionmaker() as db:
            if await jobs.succeed(db, job_id, owner, result):
                await handler.apply(db, await db.get(Job, job_id), result)
                await notify(db, job.tx_id, "job_updated", job_id=job_id, kind=job.kind)
                if job.kind == "extract":
                    await notify(db, job.tx_id, "draft_updated")
            await db.commit()
    except Exception:
        log.exception("job_apply_failed", extra={"job_id": str(job_id), "kind": job.kind})
        async with sessionmaker() as db:
            await jobs.fail(db, job_id, owner, "INTERNAL_ERROR", unknown=True)
            await _announce(db, job)


async def _announce(db: AsyncSession, job: Job) -> None:
    await notify(db, job.tx_id, "job_updated", job_id=job.id, kind=job.kind)
    await db.commit()
