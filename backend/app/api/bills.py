import hashlib
import re
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, UploadFile
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.auth import Actor, current_actor, now, tx_actor
from app.db import get_session
from app.domain.bill import Bill, BillLine, finalize_bill
from app.domain.quote import Provenance
from app.errors import ApiError
from app.models import AuditEvent, Evidence, Job, QuoteVersion, Transaction
from app.models import Bill as BillRow
from app.realtime import notify
from app.services import jobs
from app.services.ocr import run_ocr

router = APIRouter(tags=["bills"])

MAX_BILL_BYTES = 8 * 1024 * 1024
MAX_PDF_PAGES = 3


def sniff_document(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


_PAGE = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")


def pdf_pages(data: bytes) -> int:
    """Count page objects; enough to enforce a small page cap before paying for Document AI."""
    return len(_PAGE.findall(data))


def bill_view(b: BillRow) -> dict:
    candidate = (b.ocr_json or {}).get("candidate")
    return {
        "id": str(b.id),
        "version_no": b.version_no,
        "approved_version_id": str(b.approved_version_id),
        "state": b.state,
        "candidate": candidate,
        "reviewed": b.reviewed_json,
        "total_paise": b.total_paise,
        "created_at": b.created_at.isoformat(),
    }


def _reject_large(request: Request) -> None:
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        raise ApiError(411, "LENGTH_REQUIRED", "Upload size must be declared.")
    if int(length) > MAX_BILL_BYTES + 64 * 1024:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "Bills must be 8 MB or smaller.")


@router.post("/transactions/{tx_id}/bills", status_code=202, dependencies=[Depends(_reject_large)])
async def upload_bill(
    tx_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    approved_version_id: uuid.UUID = Form(...),
    consent: bool = Form(default=False),
    consent_version: str | None = Form(default=None, max_length=40),
    language: str = Form(default="en-IN"),
    file: UploadFile = File(...),
    actor: Actor = Depends(tx_actor),
    db: AsyncSession = Depends(get_session),
):
    settings = request.app.state.settings
    if language not in settings.languages:
        raise ApiError(422, "LANGUAGE_UNSUPPORTED", f"Language {language} is not supported yet.")
    if not consent or not consent_version:
        raise ApiError(422, "CONSENT_REQUIRED", "Confirm you may share this bill before uploading it.")
    await ratelimit.enforce(db, f"bill:{actor.actor_key}", limit=20, window_s=3600)
    try:
        data = await file.read(MAX_BILL_BYTES + 1)
    finally:
        await file.close()
    if len(data) > MAX_BILL_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "Bills must be 8 MB or smaller.")
    mime = sniff_document(data)
    if mime is None:
        raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "Use a photo (JPEG, PNG, WebP) or a PDF.")
    if mime == "application/pdf" and pdf_pages(data) > MAX_PDF_PAGES:
        raise ApiError(413, "TOO_MANY_PAGES", "PDF bills can have at most 3 pages.")

    tx = await db.get(Transaction, tx_id, with_for_update=True)  # parent lock first
    version = await db.get(QuoteVersion, approved_version_id)
    if version is None or version.tx_id != tx_id:
        raise ApiError(404, "NOT_FOUND", "Quote version not found.")
    if version.state != "CONFIRMED":
        raise ApiError(
            409, "VERSION_NOT_APPROVED", "Compare bills only against a quote both of you confirmed."
        )

    digest = hashlib.sha256(data).hexdigest()
    ev = Evidence(
        tx_id=tx_id,
        participant_id=actor.participant_id,
        kind="bill",
        mime=mime,
        language=language,
        sha256=digest,
        byte_size=len(data),
        content=data,
        consent_ref=f"bill-consent:{consent_version}:{actor.participant_id}",
    )
    db.add(ev)
    await db.flush()
    next_no = (await db.scalar(select(func.max(BillRow.version_no)).where(BillRow.tx_id == tx_id)) or 0) + 1
    bill = BillRow(tx_id=tx_id, evidence_id=ev.id, approved_version_id=version.id, version_no=next_no)
    job = Job(
        tx_id=tx_id,
        kind="ocr",
        evidence_id=ev.id,
        input_hash=jobs.input_hash(digest, "doc-ai-extract", language, str(ev.id)),
    )
    db.add_all([bill, job])
    tx.state = "BILL_REVIEW"
    tx.lock_version += 1
    await db.flush()
    db.add(
        AuditEvent(
            tx_id=tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="bill_uploaded",
            version_id=version.id,
            meta={"bill_no": next_no, "mime": mime, "bytes": len(data)},
        )
    )
    await notify(db, tx_id, "bill_updated", bill_id=bill.id, job_id=job.id)
    await db.commit()

    sarvam = request.app.state.sarvam
    if sarvam is None:
        raise ApiError(503, "SARVAM_NOT_CONFIGURED", "Document reading is not configured.", retryable=True)
    background.add_task(run_ocr, request.app.state.sessionmaker, sarvam, job.id)
    return {"bill_id": str(bill.id), "job_id": str(job.id)}


@router.get("/transactions/{tx_id}/bills")
async def list_bills(
    tx_id: uuid.UUID, actor: Actor = Depends(tx_actor), db: AsyncSession = Depends(get_session)
):
    rows = (
        await db.scalars(select(BillRow).where(BillRow.tx_id == tx_id).order_by(BillRow.version_no))
    ).all()
    return {"bills": [bill_view(b) for b in rows]}


async def _visible_bill(db: AsyncSession, bill_id: uuid.UUID, actor: Actor) -> BillRow:
    b = await db.get(BillRow, bill_id)
    if b is None or b.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Bill not found.")
    return b


@router.get("/bills/{bill_id}")
async def get_bill(
    bill_id: uuid.UUID, actor: Actor = Depends(current_actor), db: AsyncSession = Depends(get_session)
):
    return bill_view(await _visible_bill(db, bill_id, actor))


class ReviewIn(BaseModel):
    bill: dict


@router.post("/bills/{bill_id}/review")
async def review_bill(
    bill_id: uuid.UUID,
    body: ReviewIn,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    """A person confirms or corrects the bill lines. Changed lines carry human provenance."""
    try:
        incoming = Bill.model_validate(body.bill)
    except ValidationError as exc:
        fields = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors(include_input=False)]
        raise ApiError(
            422, "INVALID_BILL", "The bill has invalid values.", details={"fields": fields}
        ) from exc

    await db.get(Transaction, actor.tx_id, with_for_update=True)  # parent lock first
    b = await _visible_bill(db, bill_id, actor)
    # Manual entry before OCR finishes is allowed; a late OCR result never overwrites a reviewed bill.
    previous = {
        line["id"]: line
        for line in (
            (b.reviewed_json or {}).get("lines")
            or ((b.ocr_json or {}).get("candidate") or {}).get("lines")
            or []
        )
    }
    stamp = Provenance(source="human", role=actor.role, at=now())
    lines: list[BillLine] = []
    for line in incoming.lines:
        before = previous.get(line.id)
        same = before is not None and all(
            before.get(k) == getattr(line, k) for k in ("label", "quantity", "unit_paise")
        )
        prov = Provenance(**before["provenance"]) if same else stamp
        lines.append(
            line.model_copy(update={"provenance": prov, "review": before.get("review", []) if same else []})
        )
    reviewed = finalize_bill(incoming.model_copy(update={"lines": lines}))
    b.reviewed_json = reviewed.model_dump(mode="json")
    b.total_paise = reviewed.computed_total_paise
    b.state = "REVIEWED"
    db.add(
        AuditEvent(
            tx_id=actor.tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="bill_reviewed",
            meta={"bill_id": str(b.id), "lines": len(lines), "total_paise": b.total_paise},
        )
    )
    await notify(db, actor.tx_id, "bill_updated", bill_id=b.id)
    await db.commit()
    return bill_view(b)
