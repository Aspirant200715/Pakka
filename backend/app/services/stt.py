import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Evidence, Job
from app.services import jobs
from app.services.media import AUDIO_TYPES
from app.services.sarvam import SarvamClient, SarvamError

log = logging.getLogger("pakka.stt")


async def run_stt(
    sessionmaker: async_sessionmaker[AsyncSession], sarvam: SarvamClient, job_id: uuid.UUID
) -> None:
    """Claim and run one STT job. Safe to call repeatedly; only one caller wins the lease."""
    owner = jobs.new_owner()
    async with sessionmaker() as db:
        if not await jobs.claim(db, job_id, owner):
            return
        job = await db.get(Job, job_id)
        evidence = await db.get(Evidence, job.evidence_id)
        audio, kind, language = evidence.content, evidence.mime, evidence.language
        await db.commit()  # release the snapshot; no DB transaction is held during the Sarvam call

    sniffed = next((k for k, (mime, _) in AUDIO_TYPES.items() if mime == kind), "webm")
    try:
        transcript = await sarvam.transcribe(
            audio or b"",
            filename=f"evidence.{AUDIO_TYPES[sniffed][1]}",
            mime=kind,
            language=language,
            mode="codemix",
        )
    except SarvamError as e:
        async with sessionmaker() as db:
            await jobs.fail(db, job_id, owner, e.code, unknown=e.outcome_unknown)
        log.warning("stt_failed", extra={"job_id": str(job_id), "code": e.code})
        return

    async with sessionmaker() as db:
        stored = await jobs.succeed(
            db,
            job_id,
            owner,
            {
                "evidence_id": str(evidence.id),
                "transcript": transcript.text,
                "language_code": transcript.language_code,
                "provider_request_id": transcript.request_id,
            },
        )
        if stored:
            ev = await db.get(Evidence, evidence.id)
            # The original transcript is written once and never overwritten by later edits.
            if ev.source_text is None:
                ev.source_text = transcript.text
                ev.language = ev.language or transcript.language_code
        await db.commit()
