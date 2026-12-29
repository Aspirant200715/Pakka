import logging
import uuid

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.auth import Actor, current_actor
from app.db import get_session
from app.domain import readback as rb
from app.errors import ApiError
from app.models import Participant, QuoteVersion, Readback
from app.services.sarvam import SarvamError

router = APIRouter(tags=["readback"])
log = logging.getLogger("pakka.readback")


async def _version(db: AsyncSession, version_id: uuid.UUID, actor: Actor) -> QuoteVersion:
    v = await db.get(QuoteVersion, version_id)
    if v is None or v.tx_id != actor.tx_id:
        raise ApiError(404, "NOT_FOUND", "Version not found.")
    return v


async def _lang(db: AsyncSession, request: Request, actor: Actor, lang: str | None) -> str:
    if lang is None:
        lang = (await db.get(Participant, actor.participant_id)).preferred_lang
    if lang not in request.app.state.settings.languages or lang not in rb.FRAMES:
        raise ApiError(422, "LANGUAGE_UNSUPPORTED", f"Language {lang} is not supported yet.")
    return lang


def _unconfirmed(v: QuoteVersion) -> bool:
    """True when the frozen delivery date was suggested from words like "by Friday" and not confirmed."""
    return bool(((v.annotations or {}).get("delivery") or {}).get("needs_confirmation"))


def _said(v: QuoteVersion) -> str | None:
    """The delivery phrase heard in the recording, kept for display when no date was fixed."""
    return ((v.annotations or {}).get("delivery") or {}).get("source_phrase")


async def get_or_create(db: AsyncSession, request: Request, v: QuoteVersion, lang: str) -> Readback:
    existing = await db.scalar(select(Readback).where(Readback.version_id == v.id, Readback.lang == lang))
    if existing:
        return existing
    terms, version_no, tx_id, version_id = v.canonical_json, v.version_no, v.tx_id, v.id
    said, unconfirmed = _said(v), _unconfirmed(v)
    await db.commit()  # no transaction held while translating

    labels: dict[str, str] = {}
    sarvam = request.app.state.sarvam
    if lang != "en-IN" and sarvam is not None:
        for item in terms["items"]:
            try:
                translated = (await sarvam.translate(item["label"], source="en-IN", target=lang)).strip()
                if rb.in_script(translated, lang):  # mixed-script output falls back to the original
                    labels[item["id"]] = translated
            except SarvamError as e:
                # Fall back to the original label; the read-back still shows exact terms.
                log.warning("label_translation_failed", extra={"code": e.code})
    text = rb.as_text(rb.render(terms, version_no, lang, labels, said, unconfirmed))
    await db.execute(
        insert(Readback)
        .values(
            tx_id=tx_id,
            version_id=version_id,
            lang=lang,
            labels=labels,
            text=text,
            sha256=rb.content_hash(text),
        )
        .on_conflict_do_nothing(index_elements=["version_id", "lang"])
    )
    await db.commit()
    return await db.scalar(select(Readback).where(Readback.version_id == version_id, Readback.lang == lang))


@router.get("/versions/{version_id}/readback")
async def get_readback(
    version_id: uuid.UUID,
    request: Request,
    lang: str | None = Query(default=None, pattern=r"^[a-z]{2}-IN$"),
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    v = await _version(db, version_id, actor)
    lang = await _lang(db, request, actor, lang)
    r = await get_or_create(db, request, v, lang)
    v = await _version(db, version_id, actor)
    return {
        "version_id": str(v.id),
        "version_sha256": v.sha256,
        "lang": lang,
        "lines": rb.render(v.canonical_json, v.version_no, lang, r.labels, _said(v), _unconfirmed(v)),
        "text": r.text,
        "sha256": r.sha256,
        "translated_labels": bool(r.labels),
    }


@router.get("/versions/{version_id}/readback/audio")
async def get_readback_audio(
    version_id: uuid.UUID,
    request: Request,
    lang: str | None = Query(default=None, pattern=r"^[a-z]{2}-IN$"),
    actor: Actor = Depends(current_actor),
    db: AsyncSession = Depends(get_session),
):
    v = await _version(db, version_id, actor)
    lang = await _lang(db, request, actor, lang)
    r = await get_or_create(db, request, v, lang)
    if r.audio is None:
        sarvam = request.app.state.sarvam
        if sarvam is None:
            raise ApiError(503, "SARVAM_NOT_CONFIGURED", "Speech service is not configured.", retryable=True)
        await ratelimit.enforce(db, f"tts:{actor.actor_key}", limit=40, window_s=3600)
        v = await _version(db, version_id, actor)
        speech_text = rb.as_speech(
            rb.render(v.canonical_json, v.version_no, lang, r.labels, _said(v), _unconfirmed(v)), lang
        )
        readback_id = r.id
        await db.commit()
        try:
            speech = await sarvam.speak(speech_text, language=lang)
        except SarvamError as e:
            raise ApiError(
                503 if e.retryable else 502,
                e.code,
                "Could not generate audio right now.",
                retryable=e.retryable,
            ) from e
        # Conditional write: a concurrent request that finished first keeps its audio.
        await db.execute(
            update(Readback)
            .where(Readback.id == readback_id, Readback.audio.is_(None))
            .values(audio=speech.audio)
        )
        await db.commit()
        r = await db.scalar(
            select(Readback).where(Readback.id == readback_id).execution_options(populate_existing=True)
        )
    return Response(r.audio, media_type="audio/wav", headers={"Cache-Control": "private, max-age=3600"})
