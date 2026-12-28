import hashlib
import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.auth import Actor, current_actor, tx_actor
from app.db import get_session
from app.errors import ApiError
from app.models import AuditEvent, Evidence, Job
from app.realtime import notify
from app.services import jobs
from app.services.media import (
    AUDIO_TYPES,
    MAX_AUDIO_BYTES,
    MAX_AUDIO_SECONDS,
    MAX_TEXT_CHARS,
    sniff_audio,
    wav_seconds,
)
from app.services.ocr import run_ocr
from app.services.runner import run_job

router = APIRouter(tags=["evidence"])

MULTIPART_OVERHEAD = 64 * 1024


class EvidenceOut(BaseModel):
    evidence_id: uuid.UUID
    kind: Literal["audio", "text"]
    job_id: uuid.UUID | None
    source_text: str | None


class JobOut(BaseModel):
    id: uuid.UUID
    kind: str
    state: str
    error_code: str | None
    result: dict | None
    poll_after_ms: int | None


def _reject_large_bodies(request: Request) -> None:
    """Refuse oversized uploads from Content-Length before the multipart body is parsed."""
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        raise ApiError(411, "LENGTH_REQUIRED", "Upload size must be declared.")
    if int(length) > MAX_AUDIO_BYTES + MULTIPART_OVERHEAD:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "Recordings must be 5 MB or smaller.")


@router.post(
    "/transactions/{tx_id}/evidence",
    status_code=202,
    response_model=EvidenceOut,
    dependencies=[Depends(_reject_large_bodies)],
)
async def add_evidence(
    tx_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    kind: Literal["audio", "text"] = Form(...),
    text: str | None = Form(default=None),
    language: str | None = Form(default=None),
    consent: bool = Form(default=False),
    consent_version: str | None = Form(default=None, max_length=40),
    file: UploadFile | None = File(default=None),
    actor: Actor = Depends(tx_actor),
    db: AsyncSession = Depends(get_session),
):
    settings = request.app.state.settings
    if language is not None and language not in settings.languages:
        raise ApiError(422, "LANGUAGE_UNSUPPORTED", f"Language {language} is not supported yet.")
    await ratelimit.enforce(db, f"evidence:{actor.actor_key}", limit=30, window_s=3600)

    if kind == "text":
        if file is not None or not text or not text.strip():
            raise ApiError(422, "INVALID_DATA", "Typed evidence needs text and no file.")
        if len(text) > MAX_TEXT_CHARS:
            raise ApiError(413, "PAYLOAD_TOO_LARGE", "Typed quotes must be 4,000 characters or fewer.")
        raw = text.encode()
        ev = Evidence(
            tx_id=tx_id,
            participant_id=actor.participant_id,
            kind="text",
            mime="text/plain; charset=utf-8",
            language=language,
            sha256=hashlib.sha256(raw).hexdigest(),
            byte_size=len(raw),
            source_text=text,
        )
        db.add(ev)
        await db.flush()
        _audit(db, actor, "evidence_added", {"kind": "text"})
        await notify(db, tx_id, "evidence_added", evidence_id=ev.id)
        await db.commit()
        return EvidenceOut(evidence_id=ev.id, kind="text", job_id=None, source_text=text)

    # Audio: explicit consent is required before anything is stored or sent to Sarvam.
    if not consent or not consent_version:
        raise ApiError(422, "CONSENT_REQUIRED", "Recording needs explicit consent first.")
    if file is None or text:
        raise ApiError(422, "INVALID_DATA", "Audio evidence needs one file and no text.")
    try:
        data = await file.read(MAX_AUDIO_BYTES + 1)
    finally:
        await file.close()
    if len(data) > MAX_AUDIO_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "Recordings must be 5 MB or smaller.")
    sniffed = sniff_audio(data)
    if sniffed is None:
        raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "Use a WebM, Ogg, WAV, MP3 or M4A recording.")
    if sniffed == "wav":
        seconds = wav_seconds(data)
        if seconds is None:
            raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "This WAV file could not be read.")
        if seconds > MAX_AUDIO_SECONDS + 0.5:
            raise ApiError(413, "AUDIO_TOO_LONG", "Recordings must be 30 seconds or shorter.")
    # shortcut: non-WAV duration relies on the recorder UI and Sarvam's 30 s REST limit; decode if abused.

    digest = hashlib.sha256(data).hexdigest()
    ev = Evidence(
        tx_id=tx_id,
        participant_id=actor.participant_id,
        kind="audio",
        mime=AUDIO_TYPES[sniffed][0],
        language=language,
        sha256=digest,
        byte_size=len(data),
        content=data,
        consent_ref=f"audio-consent:{consent_version}:{actor.participant_id}",
    )
    db.add(ev)
    await db.flush()
    job = Job(
        tx_id=tx_id,
        kind="stt",
        evidence_id=ev.id,
        input_hash=jobs.input_hash(
            digest, settings.sarvam_stt_model, language or "auto", "codemix", str(ev.id)
        ),
    )
    db.add(job)
    await db.flush()
    _audit(db, actor, "evidence_added", {"kind": "audio", "bytes": len(data)})
    await notify(db, tx_id, "evidence_added", evidence_id=ev.id, job_id=job.id)
    await db.commit()

    sarvam = request.app.state.sarvam
    if sarvam is None:
        raise ApiError(503, "SARVAM_NOT_CONFIGURED", "Speech service is not configured.", retryable=True)
    background.add_task(run_job, request.app.state.sessionmaker, sarvam, job.id)
    return EvidenceOut(evidence_id=ev.id, kind="audio", job_id=job.id, source_text=None)


@router.get("/transactions/{tx_id}/evidence")
async def list_evidence(
    tx_id: uuid.UUID, actor: Actor = Depends(tx_actor), db: AsyncSession = Depends(get_session)
):
    """Transcripts and typed quotes of this transaction (no audio bytes), oldest first."""
    rows = (
        await db.scalars(
            select(Evidence)
            .where(Evidence.tx_id == tx_id, Evidence.deleted_at.is_(None), Evidence.kind != "bill")
            .order_by(Evidence.created_at)
        )
    ).all()
    return {
        "evidence": [
            {
                "id": str(e.id),
                "kind": e.kind,
                "language": e.language,
                "source_text": e.source_text,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(
    job_id: uuid.UUID,
    background: BackgroundTasks,
    request: Request,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    job = await _visible_job(db, job_id, actor)
    sarvam = request.app.state.sarvam
    # Document AI jobs poll upstream for minutes: resume them in the background, never inline.
    if job.kind == "ocr" and job.state in ("QUEUED", "SUBMITTED") and sarvam is not None:
        background.add_task(run_ocr, request.app.state.sessionmaker, sarvam, job_id)
        return _job_response(job)
    # A fetch after reconnect also drives recovery: a queued job left behind by a restart runs here.
    if job.state == "QUEUED" and sarvam is not None:
        await db.commit()
        await run_job(request.app.state.sessionmaker, request.app.state.sarvam, job_id)
        db.expire_all()
        job = await _visible_job(db, job_id, actor)
    elif job.state == "RUNNING":
        await jobs.mark_stale(db, job_id)
        await db.commit()
        db.expire_all()
        job = await _visible_job(db, job_id, actor)
    return _job_response(job)


@router.post("/jobs/{job_id}/retry", response_model=JobOut)
async def retry_job(
    job_id: uuid.UUID,
    request: Request,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    job = await _visible_job(db, job_id, actor)
    await ratelimit.enforce(db, f"retry:{actor.actor_key}", limit=20, window_s=3600)
    if not await jobs.requeue(db, job_id, actor.tx_id):
        raise ApiError(409, "JOB_NOT_RETRYABLE", f"Job is {job.state}; only failed jobs can be retried.")
    db.expire_all()
    return _job_response(await _visible_job(db, job_id, actor))


async def _visible_job(db: AsyncSession, job_id: uuid.UUID, actor: Actor) -> Job:
    job = await db.get(Job, job_id)
    if job is None or job.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Job not found.")
    return job


def _job_response(job: Job) -> JSONResponse:
    active = job.state in jobs.ACTIVE
    body = JobOut(
        id=job.id,
        kind=job.kind,
        state=job.state,
        error_code=job.error_code,
        result=job.result if job.state == "SUCCEEDED" else None,
        poll_after_ms=2000 if active else None,
    )
    return JSONResponse(body.model_dump(mode="json"), status_code=202 if active else 200)


def _audit(db: AsyncSession, actor: Actor, event: str, meta: dict) -> None:
    db.add(
        AuditEvent(
            tx_id=actor.tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type=event,
            meta=meta,
        )
    )
