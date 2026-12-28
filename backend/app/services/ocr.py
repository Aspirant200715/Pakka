"""Bill OCR as a resumable Document AI job.

1. Claim the QUEUED job, submit the document outside any DB transaction.
2. Store Sarvam's job id immediately (SUBMITTED), so a crash resumes polling instead of re-billing.
3. Poll status server-side (Document AI has no callback), renewing the lease each round.
4. On completion parse the result into an untrusted candidate; a bill a person already reviewed
   is never overwritten by a late OCR result.
"""

import asyncio
import logging
import time
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.bill import OCR_INSTRUCTIONS, OCR_SCHEMA, from_ocr
from app.models import Bill as BillRow
from app.models import Evidence, Job
from app.realtime import notify
from app.services import jobs
from app.services.sarvam import SarvamClient, SarvamError

log = logging.getLogger("pakka.ocr")
POLL_EVERY_S = 3.0
MAX_WAIT_S = 150.0
EXT = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


async def _finish(db: AsyncSession, job: Job, bill_state: str) -> None:
    row = await db.scalar(select(BillRow).where(BillRow.evidence_id == job.evidence_id))
    if row is not None:
        if row.state == "OCR_PENDING":  # never touch a bill a person already reviewed
            row.state = bill_state
        await notify(db, job.tx_id, "bill_updated", bill_id=row.id)
    await notify(db, job.tx_id, "job_updated", job_id=job.id, kind=job.kind)
    await db.commit()


async def _fail(sm, job: Job, owner: str, code: str, *, unknown: bool) -> None:
    async with sm() as db:
        await jobs.fail(db, job.id, owner, code, unknown=unknown)
        await _finish(db, job, "FAILED")
    log.warning("ocr_failed", extra={"job_id": str(job.id), "code": code})


async def run_ocr(sm: async_sessionmaker[AsyncSession], sarvam: SarvamClient, job_id: uuid.UUID) -> None:
    owner = jobs.new_owner()
    async with sm() as db:
        job = await db.get(Job, job_id)
        if job is None or job.kind != "ocr":
            return
        if job.state == "QUEUED":
            if not await jobs.claim(db, job_id, owner):
                return
            ev = await db.get(Evidence, job.evidence_id)
            document, mime, language = ev.content or b"", ev.mime, ev.language or "en-IN"
            provider_id = None
        elif job.state == "SUBMITTED":
            if not await jobs.claim_poll(db, job_id, owner):
                return
            provider_id = job.provider_job_id
        else:
            return
        job = await db.get(Job, job_id)
        await db.commit()

    if provider_id is None:
        try:
            provider_id = await sarvam.docai_extract(
                document,
                filename=f"bill.{EXT.get(mime, 'bin')}",
                mime=mime,
                schema=OCR_SCHEMA,
                language=language,
                instructions=OCR_INSTRUCTIONS,
            )
        except SarvamError as e:
            await _fail(sm, job, owner, e.code, unknown=e.outcome_unknown)
            return
        async with sm() as db:
            if not await jobs.mark_submitted(db, job_id, owner, provider_id):
                return

    deadline = time.monotonic() + MAX_WAIT_S
    result: dict | None = None
    while time.monotonic() < deadline:
        try:
            status = await sarvam.docai_status(provider_id)
        except SarvamError as e:
            if not e.retryable:
                await _fail(sm, job, owner, e.code, unknown=False)
                return
            status = {}
        state = status.get("status")
        if state in ("completed", "partially_completed"):
            try:
                result = (await sarvam.docai_results(provider_id)).get("result") or {}
            except SarvamError as e:
                await _fail(sm, job, owner, e.code, unknown=False)
                return
            break
        if state in ("failed", "rejected"):
            await _fail(sm, job, owner, f"DOCAI_{state.upper()}", unknown=False)
            return
        await asyncio.sleep(POLL_EVERY_S)
        async with sm() as db:
            if not await jobs.renew(db, job_id, owner):
                return  # another worker took over this job
    if result is None:
        return  # still processing upstream; the lease lapses and the next resync resumes polling

    bill = from_ocr(result if isinstance(result, dict) else {})
    async with sm() as db:
        payload = {"found": bill is not None, "provider_job_id": provider_id}
        if await jobs.succeed(db, job_id, owner, payload):
            b = await db.scalar(select(BillRow).where(BillRow.evidence_id == job.evidence_id))
            if b is not None:
                if b.state == "OCR_PENDING":
                    b.ocr_json = {"raw": result, "candidate": bill.model_dump(mode="json") if bill else None}
                    if bill is not None:
                        b.total_paise = bill.computed_total_paise
            await _finish(db, job, "NEEDS_REVIEW" if bill is not None else "FAILED")
        else:
            await db.commit()
