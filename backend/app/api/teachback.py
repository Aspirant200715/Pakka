"""Teach-back API: the customer says the agreed total back before confirming.

An attempt allocates its number under a row lock, calls Sarvam outside any lock (Saaras for speech,
Sarvam 105B to point at the amount), then re-checks the version before saving. A result that arrives
after the quote was revised never unblocks anything. Answers are kept as text only; audio is not stored.
"""

import hashlib
import uuid

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import idempotency, ratelimit
from app.auth import Actor, current_actor
from app.db import get_session
from app.domain import teachback as tb
from app.errors import ApiError
from app.models import (
    ACTIVE_VERSION_STATES,
    AuditEvent,
    Participant,
    QuoteVersion,
    TeachbackAttempt,
    TeachbackChallenge,
    Transaction,
)
from app.realtime import notify
from app.schemas import Lang
from app.services.media import AUDIO_TYPES, sniff_audio
from app.services.sarvam import SarvamError

router = APIRouter(tags=["teachback"])

MAX_ANSWER_CHARS = 300
MAX_ANSWER_BYTES = 2 * 1024 * 1024  # a spoken answer is a few seconds
FAILED = ("CONFLICT", "APPROXIMATE", "UNKNOWN")
DONE = ("PASSED", "MANUAL_REVIEWED")


class StartIn(BaseModel):
    lang: Lang | None = None


class ReviewIn(BaseModel):
    confirm: bool


def _current(tx: Transaction, version: QuoteVersion | None) -> bool:
    return (
        version is not None and tx.current_version_id == version.id and version.state in ACTIVE_VERSION_STATES
    )


async def _failed(db: AsyncSession, challenge_id: uuid.UUID) -> int:
    return await db.scalar(
        select(func.count())
        .select_from(TeachbackAttempt)
        .where(TeachbackAttempt.challenge_id == challenge_id, TeachbackAttempt.match_result.in_(FAILED))
    )


async def _view(db: AsyncSession, c: TeachbackChallenge) -> dict:
    last = await db.scalar(
        select(TeachbackAttempt)
        .where(TeachbackAttempt.challenge_id == c.id, TeachbackAttempt.match_result != "PENDING")
        .order_by(TeachbackAttempt.attempt_no.desc())
        .limit(1)
    )
    failed = await _failed(db, c.id)
    out = {
        "id": str(c.id),
        "field": c.field_path,
        "prompt": c.prompt,
        "prompt_lang": c.prompt_lang,
        "status": c.status,
        "attempts": c.attempts,
        "attempts_left": max(0, tb.MAX_ATTEMPTS - c.attempts),
        "can_review_together": c.status == "RETRY" and failed >= tb.MANUAL_AFTER,
        "last": None,
    }
    if last is not None:
        norm = last.normalized or {}
        out["last"] = {
            "result": last.match_result,
            "answer_text": last.answer_text,
            "heard_paise": norm.get("heard_paise"),
            # The agreed amount is shown only after a wrong answer, to explain the difference.
            "agreed_paise": norm.get("agreed_paise") if last.match_result == "CONFLICT" else None,
        }
    return out


async def _own(db: AsyncSession, challenge_id: uuid.UUID, actor: Actor, *, lock: bool = False):
    c = await db.get(TeachbackChallenge, challenge_id, with_for_update=lock)
    if c is None or c.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Question not found.")
    if c.participant_id != actor.participant_id:
        raise ApiError(403, "FORBIDDEN", "Only the person asked can answer this question.")
    return c


async def required_done(db: AsyncSession, tx: Transaction, version_id: uuid.UUID, actor: Actor) -> bool:
    """Approval guard: True when this person has nothing left to say back for this version."""
    if not (tx.teachback and actor.role == "customer"):
        return True
    done = await db.scalar(
        select(func.count())
        .select_from(TeachbackChallenge)
        .where(
            TeachbackChallenge.version_id == version_id,
            TeachbackChallenge.participant_id == actor.participant_id,
            TeachbackChallenge.field_path.in_(tb.FIELDS),
            TeachbackChallenge.status.in_(DONE),
        )
    )
    return done == len(tb.FIELDS)


@router.post("/versions/{version_id}/teachback")
async def start(
    version_id: uuid.UUID,
    body: StartIn,
    request: Request,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    tx = await db.get(Transaction, actor.tx_id)
    version = await db.get(QuoteVersion, version_id)
    if version is None or version.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Version not found.")
    if not (tx.teachback and actor.role == "customer"):
        return {"required": False, "challenges": []}
    if not _current(tx, version):
        raise ApiError(409, "STALE_VERSION", "This quote was replaced or already settled. Reload it.")
    me = await db.get(Participant, actor.participant_id)
    lang = body.lang or me.preferred_lang
    if lang not in tb.QUESTIONS or lang not in request.app.state.settings.languages:
        raise ApiError(422, "LANGUAGE_UNSUPPORTED", f"Language {lang} is not supported yet.")

    for field in tb.FIELDS:
        value = tb.expected(version.canonical_json, field)
        await db.execute(
            insert(TeachbackChallenge)
            .values(
                tx_id=tx.id,
                version_id=version.id,
                participant_id=actor.participant_id,
                field_path=field,
                expected_digest=tb.expected_digest(str(version.id), field, value),
                prompt_lang=lang,
                prompt=tb.QUESTIONS[lang][field],
            )
            .on_conflict_do_nothing(index_elements=["version_id", "participant_id", "field_path"])
        )
        # Same question in the person's newly chosen language, while it is still open.
        await db.execute(
            update(TeachbackChallenge)
            .where(
                TeachbackChallenge.version_id == version.id,
                TeachbackChallenge.participant_id == actor.participant_id,
                TeachbackChallenge.field_path == field,
                TeachbackChallenge.status.in_(("OPEN", "RETRY")),
                TeachbackChallenge.prompt_lang != lang,
            )
            .values(prompt_lang=lang, prompt=tb.QUESTIONS[lang][field])
        )
    await db.commit()
    rows = (
        await db.scalars(
            select(TeachbackChallenge).where(
                TeachbackChallenge.version_id == version.id,
                TeachbackChallenge.participant_id == actor.participant_id,
            )
        )
    ).all()
    return {"required": True, "challenges": [await _view(db, c) for c in rows]}


@router.get("/teachback/{challenge_id}")
async def get_challenge(
    challenge_id: uuid.UUID, actor: Actor = Depends(current_actor), db: AsyncSession = Depends(get_session)
):
    return await _view(db, await _own(db, challenge_id, actor))


@router.get("/teachback/{challenge_id}/audio")
async def question_audio(
    challenge_id: uuid.UUID,
    request: Request,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    c = await _own(db, challenge_id, actor)
    sarvam = request.app.state.sarvam
    if sarvam is None:
        raise ApiError(503, "SARVAM_NOT_CONFIGURED", "Speech service is not configured.", retryable=True)
    await ratelimit.enforce(db, f"tts:{actor.actor_key}", limit=40, window_s=3600)
    prompt, lang = c.prompt, c.prompt_lang
    await db.commit()
    try:
        speech = await sarvam.speak(prompt, language=lang)
    except SarvamError as e:
        raise ApiError(503 if e.retryable else 502, e.code, "Could not read the question aloud.") from e
    return Response(
        content=speech.audio, media_type=speech.mime, headers={"Cache-Control": "private, max-age=3600"}
    )


@router.post("/teachback/{challenge_id}/attempts")
async def answer(
    challenge_id: uuid.UUID,
    request: Request,
    answer_text: str | None = Form(default=None),
    consent: bool = Form(default=False),
    consent_version: str | None = Form(default=None, max_length=40),
    file: UploadFile | None = File(default=None),
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    key = idempotency.require_key(request)
    sarvam = request.app.state.sarvam
    if sarvam is None:
        raise ApiError(503, "SARVAM_NOT_CONFIGURED", "Speech service is not configured.", retryable=True)

    # Validate the answer before anything is stored or sent.
    audio: bytes | None = None
    if file is not None:
        if answer_text:
            raise ApiError(422, "INVALID_DATA", "Send a recording or typed words, not both.")
        if not consent or not consent_version:
            raise ApiError(422, "CONSENT_REQUIRED", "Recording needs explicit consent first.")
        try:
            audio = await file.read(MAX_ANSWER_BYTES + 1)
        finally:
            await file.close()
        if len(audio) > MAX_ANSWER_BYTES:
            raise ApiError(413, "PAYLOAD_TOO_LARGE", "Answers must be 2 MB or smaller.")
        kind = sniff_audio(audio)
        if kind is None:
            raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "Use a WebM, Ogg, WAV, MP3 or M4A recording.")
        mime, ext = AUDIO_TYPES[kind]
    else:
        answer_text = (answer_text or "").strip()
        if not answer_text:
            raise ApiError(422, "INVALID_DATA", "Say or type your answer.")
        if len(answer_text) > MAX_ANSWER_CHARS:
            raise ApiError(413, "PAYLOAD_TOO_LARGE", "Answers must be 300 characters or fewer.")

    await ratelimit.enforce(db, f"teachback:{actor.actor_key}", limit=30, window_s=3600)
    req_hash = idempotency.request_hash(
        "POST",
        request.url.path,
        {"text": answer_text, "audio": None if audio is None else hashlib.sha256(audio).hexdigest()},
    )
    replay = await idempotency.begin(db, actor.actor_key, key, "POST", request.url.path, req_hash)
    if replay:
        return JSONResponse(replay[1], status_code=replay[0])

    # 1. Under lock: check the question is still open and allocate the attempt number.
    tx = await db.get(Transaction, actor.tx_id, with_for_update=True)
    c = await _own(db, challenge_id, actor, lock=True)
    version = await db.get(QuoteVersion, c.version_id)
    if not _current(tx, version):
        raise ApiError(409, "STALE_VERSION", "This quote was replaced. Answer the question for the new one.")
    if c.status == "PROCESSING":
        raise ApiError(409, "IN_PROGRESS", "Your last answer is still being checked.", retryable=True)
    if c.status not in ("OPEN", "RETRY"):
        raise ApiError(409, "TEACHBACK_CLOSED", "This question is already answered.")
    if c.attempts >= tb.MAX_ATTEMPTS:
        raise ApiError(409, "ATTEMPTS_EXHAUSTED", "No tries left. Go through the quote together instead.")
    previous = c.status
    c.attempts += 1
    c.status = "PROCESSING"
    attempt = TeachbackAttempt(
        challenge_id=c.id, attempt_no=c.attempts, answer_source="voice" if audio else "typed"
    )
    db.add(attempt)
    await db.flush()
    attempt_id, lang, field, version_id = attempt.id, c.prompt_lang, c.field_path, c.version_id
    agreed = tb.expected(version.canonical_json, field)
    await db.commit()

    # 2. No lock held: Saaras for speech, Sarvam 105B to point at the amount.
    result, heard, model_out, error = "ERROR", None, None, None
    try:
        if audio is not None:
            t = await sarvam.transcribe(
                audio, filename=f"answer.{ext}", mime=mime, language=lang, mode="codemix"
            )
            answer_text = t.text.strip()
        if answer_text:
            try:
                model_out = await sarvam.chat_json(
                    tb.answer_messages(answer_text), schema_name="teachback_answer", schema=tb.ANSWER_SCHEMA
                )
            except SarvamError:
                model_out = None  # the deterministic reading below still applies
            result, heard = tb.judge(answer_text, model_out, agreed)
        else:
            result = "UNKNOWN"
    except SarvamError as e:
        error = e.code

    # 3. Under lock again: save, unless the quote changed meanwhile.
    tx = await db.get(Transaction, actor.tx_id, with_for_update=True)
    c = await db.get(TeachbackChallenge, challenge_id, with_for_update=True)
    attempt = await db.get(TeachbackAttempt, attempt_id)
    version = await db.get(QuoteVersion, version_id)
    attempt.answer_text = answer_text or None
    attempt.match_result = result
    attempt.model = request.app.state.settings.sarvam_llm_model if model_out is not None else None
    attempt.normalized = {"heard_paise": heard, "agreed_paise": agreed, "model": model_out, "error": error}
    if not _current(tx, version):
        c.status = "SUPERSEDED"
    elif result == "MATCH":
        c.status = "PASSED"
    elif result == "ERROR":
        c.attempts -= 1  # a provider failure is not the person's mistake
        c.status = previous
    else:
        c.status = "RETRY"
    if c.status in ("PASSED", "RETRY"):
        db.add(
            AuditEvent(
                tx_id=tx.id,
                actor_participant_id=actor.participant_id,
                role=actor.role,
                event_type="teachback_passed" if c.status == "PASSED" else "teachback_retry",
                version_id=version_id,
                meta={"field": field, "attempt": attempt.attempt_no, "source": attempt.answer_source},
            )
        )
    await db.flush()
    payload = await _view(db, c)
    if error:
        payload["error"] = error
    status = 503 if error else 200
    await idempotency.finish(db, actor.actor_key, key, status, payload)
    await notify(db, tx.id, "teachback_updated", role=actor.role)
    await db.commit()
    return JSONResponse(payload, status_code=status)


@router.post("/teachback/{challenge_id}/review-together")
async def review_together(
    challenge_id: uuid.UUID,
    body: ReviewIn,
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    """After repeated wrong answers both people go through the quote together. Recorded as a manual
    review, never as a pass."""
    if body.confirm is not True:
        raise ApiError(422, "CONFIRM_REQUIRED", "Confirm that you went through the quote together.")
    tx = await db.get(Transaction, actor.tx_id, with_for_update=True)
    c = await _own(db, challenge_id, actor, lock=True)
    if not _current(tx, await db.get(QuoteVersion, c.version_id)):
        raise ApiError(409, "STALE_VERSION", "This quote was replaced. Reload it.")
    if c.status != "RETRY" or await _failed(db, c.id) < tb.MANUAL_AFTER:
        raise ApiError(409, "TEACHBACK_NOT_ELIGIBLE", "Answer the question first.")
    c.status = "MANUAL_REVIEWED"
    db.add(
        AuditEvent(
            tx_id=tx.id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="teachback_manual_review",
            version_id=c.version_id,
            meta={"field": c.field_path, "attempts": c.attempts},
        )
    )
    await db.flush()
    payload = await _view(db, c)
    await notify(db, tx.id, "teachback_updated", role=actor.role)
    await db.commit()
    return payload
