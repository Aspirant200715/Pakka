"""Translate short line labels (bill lines, quote changes) into a participant's language with Mayura.

Only labels are translated; amounts, quantities and dates are never sent or changed. A translation is
used only when it is in the target script (the read-back's own check); otherwise the original is kept.
Results are cached in memory per (label, language), so a repeated view makes no new Sarvam call.
"""

import logging
import uuid
from collections import OrderedDict

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.auth import Actor, tx_actor
from app.db import get_session
from app.domain import readback as rb
from app.errors import ApiError
from app.schemas import Lang
from app.services.sarvam import SarvamError

router = APIRouter(tags=["labels"])
log = logging.getLogger("pakka.labels")

_CACHE: OrderedDict[tuple[str, str], str | None] = OrderedDict()
_CACHE_MAX = 2000  # shortcut: per process and lost on restart; a shared table if several instances run


class LabelsIn(BaseModel):
    lang: Lang
    labels: list[str] = Field(max_length=40)


@router.post("/transactions/{tx_id}/labels")
async def translate_labels(
    tx_id: uuid.UUID,
    body: LabelsIn,
    request: Request,
    actor: Actor = Depends(tx_actor),
    db: AsyncSession = Depends(get_session),
):
    if body.lang not in request.app.state.settings.languages or body.lang not in rb.FRAMES:
        raise ApiError(422, "LANGUAGE_UNSUPPORTED", f"Language {body.lang} is not supported yet.")
    labels = list(dict.fromkeys(label.strip()[:120] for label in body.labels if label.strip()))
    out: dict[str, str | None] = {}
    if body.lang == "en-IN":
        return {"labels": {label: None for label in labels}}
    missing = [label for label in labels if (label, body.lang) not in _CACHE]
    if missing:
        await ratelimit.enforce(db, f"labels:{actor.actor_key}", limit=60, window_s=3600)
        await db.commit()  # no transaction held while calling Sarvam
        sarvam = request.app.state.sarvam
        for label in missing:
            text: str | None = None
            if sarvam is not None:
                try:
                    candidate = (await sarvam.translate(label, source="en-IN", target=body.lang)).strip()
                    lo, hi = rb.SCRIPT_RANGES.get(body.lang, (0, 0))
                    native = any(
                        lo <= ord(ch) <= hi for ch in candidate
                    )  # a real translation, not echoed English
                    text = candidate if native and rb.in_script(candidate, body.lang) else None
                except SarvamError as e:
                    log.warning("label_translation_failed", extra={"code": e.code})
                    continue  # not cached: the next view tries again
            _CACHE[(label, body.lang)] = text
            if len(_CACHE) > _CACHE_MAX:
                _CACHE.popitem(last=False)
    for label in labels:
        out[label] = _CACHE.get((label, body.lang))
    return {"labels": out}
