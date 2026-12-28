import struct
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select, update

from app.main import create_app
from app.models import Evidence, Job
from app.services.sarvam import SarvamError, Transcript
from tests.conftest import bearer, join, start_tx

API = "/api/v1"


def wav(seconds: float, rate: int = 16000) -> bytes:
    data = b"\x00\x00" * int(rate * seconds)
    fmt = struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)
    return (
        b"RIFF"
        + struct.pack("<I", 36 + len(data))
        + b"WAVE"
        + b"fmt "
        + struct.pack("<I", 16)
        + fmt
        + b"data"
        + struct.pack("<I", len(data))
        + data
    )


class FakeSarvam:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0

    async def aclose(self):
        pass

    async def transcribe(self, audio, *, filename, mime, language=None, mode="transcribe"):
        self.calls += 1
        r = self.results.pop(0) if self.results else Transcript("keyboard 1500 service 300", "kn-IN", "req-1")
        if isinstance(r, Exception):
            raise r
        return r


def use(api, fake):
    api._transport.app.state.sarvam = fake
    return fake


async def upload_audio(api, owner, data=None, **form):
    fields = {"kind": "audio", "consent": "true", "consent_version": "v1", **form}
    return await api.post(
        f"{API}/transactions/{owner['transaction_id']}/evidence",
        data=fields,
        files={"file": ("rec.webm", data if data is not None else wav(3), "audio/webm")},
        headers=bearer(owner["owner_token"]),
    )


async def test_typed_quote_is_stored_as_text_evidence(api, db):
    owner = await start_tx(api)
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/evidence",
        data={"kind": "text", "text": "keyboard 1500, service 300"},
        headers=bearer(owner["owner_token"]),
    )
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["kind"] == "text" and body["job_id"] is None
    ev = await db.get(Evidence, body["evidence_id"])
    assert ev.source_text == "keyboard 1500, service 300" and ev.consent_ref is None


async def test_audio_requires_explicit_consent(api):
    owner = await start_tx(api)
    use(api, FakeSarvam())
    r = await upload_audio(api, owner, consent="false")
    assert r.status_code == 422 and r.json()["code"] == "CONSENT_REQUIRED"


async def test_audio_type_is_checked_by_content_not_name(api):
    owner = await start_tx(api)
    use(api, FakeSarvam())
    r = await upload_audio(api, owner, data=b"<html>not audio</html>")
    assert r.status_code == 415


async def test_oversized_upload_is_rejected_before_parsing(api):
    owner = await start_tx(api)
    use(api, FakeSarvam())
    r = await upload_audio(api, owner, data=b"\x1a\x45\xdf\xa3" + b"\x00" * (6 * 1024 * 1024))
    assert r.status_code == 413


async def test_wav_longer_than_30_seconds_is_rejected(api):
    owner = await start_tx(api)
    fake = use(api, FakeSarvam())
    r = await upload_audio(api, owner, data=wav(31))
    assert r.status_code == 413 and r.json()["code"] == "AUDIO_TOO_LONG"
    assert fake.calls == 0


async def test_audio_is_transcribed_and_transcript_preserved(api, db):
    owner = await start_tx(api)
    fake = use(api, FakeSarvam())
    r = await upload_audio(api, owner, language="kn-IN")
    assert r.status_code == 202, r.text
    job_id = r.json()["job_id"]
    j = await api.get(f"{API}/jobs/{job_id}", headers=bearer(owner["owner_token"]))
    assert j.status_code == 200
    body = j.json()
    assert body["state"] == "SUCCEEDED"
    assert body["result"]["transcript"] == "keyboard 1500 service 300"
    ev = await db.get(Evidence, r.json()["evidence_id"])
    assert ev.source_text == "keyboard 1500 service 300" and ev.consent_ref.startswith("audio-consent:v1:")
    assert fake.calls == 1


async def test_counterparty_can_upload_and_read_own_tx_jobs_only(api):
    owner = await start_tx(api)
    provider = await join(api, owner)
    use(api, FakeSarvam())
    r = await upload_audio(api, {**owner, "owner_token": provider["session_token"]})
    assert r.status_code == 202
    other = await start_tx(api)
    j = await api.get(f"{API}/jobs/{r.json()['job_id']}", headers=bearer(other["owner_token"]))
    assert j.status_code == 404


async def test_failed_job_needs_explicit_retry(api):
    owner = await start_tx(api)
    fake = use(api, FakeSarvam(SarvamError("SARVAM_RATE_LIMITED", "busy", status=429, retryable=True)))
    job_id = (await upload_audio(api, owner)).json()["job_id"]
    j = (await api.get(f"{API}/jobs/{job_id}", headers=bearer(owner["owner_token"]))).json()
    assert j["state"] == "FAILED" and j["error_code"] == "SARVAM_RATE_LIMITED"
    assert fake.calls == 1  # polling a failed job does not silently re-run it
    r = await api.post(f"{API}/jobs/{job_id}/retry", headers=bearer(owner["owner_token"]))
    assert r.status_code == 202 and r.json()["state"] == "QUEUED"
    j = (await api.get(f"{API}/jobs/{job_id}", headers=bearer(owner["owner_token"]))).json()
    assert j["state"] == "SUCCEEDED" and fake.calls == 2


async def test_unknown_upstream_outcome_is_not_resubmitted(api):
    owner = await start_tx(api)
    fake = use(api, FakeSarvam(SarvamError("SARVAM_TIMEOUT", "slow", outcome_unknown=True)))
    job_id = (await upload_audio(api, owner)).json()["job_id"]
    for _ in range(2):
        j = (await api.get(f"{API}/jobs/{job_id}", headers=bearer(owner["owner_token"]))).json()
    assert j["state"] == "UNKNOWN_SUBMISSION" and fake.calls == 1


async def test_expired_lease_becomes_unknown_submission(api, db):
    owner = await start_tx(api)
    use(api, FakeSarvam())
    job_id = (await upload_audio(api, owner)).json()["job_id"]
    await db.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(
            state="RUNNING", lease_owner="dead-worker", lease_until=datetime.now(UTC) - timedelta(seconds=1)
        )
    )
    await db.commit()
    j = (await api.get(f"{API}/jobs/{job_id}", headers=bearer(owner["owner_token"]))).json()
    assert j["state"] == "UNKNOWN_SUBMISSION" and j["error_code"] == "LEASE_EXPIRED"


async def test_queued_job_resumes_after_restart(api, db, settings):
    owner = await start_tx(api)
    use(api, FakeSarvam())
    job_id = (await upload_audio(api, owner)).json()["job_id"]
    # Simulate a crash before the background task ran: job back to QUEUED, then a brand new app process.
    await db.execute(update(Job).where(Job.id == job_id).values(state="QUEUED", result=None))
    await db.commit()
    fresh = create_app(settings)
    async with fresh.router.lifespan_context(fresh):
        fake = FakeSarvam(Transcript("resumed", "hi-IN", "req-2"))
        fresh.state.sarvam = fake
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=fresh), base_url="http://t") as c:
            j = (await c.get(f"{API}/jobs/{job_id}", headers=bearer(owner["owner_token"]))).json()
    assert j["state"] == "SUCCEEDED" and j["result"]["transcript"] == "resumed" and fake.calls == 1
    assert (await db.scalar(select(Job.attempts).where(Job.id == job_id))) == 2


async def test_malformed_wav_header_is_rejected_not_500(api):
    owner = await start_tx(api)
    fake = use(api, FakeSarvam())
    truncated = b"RIFF\x00\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00"
    r = await upload_audio(api, owner, data=truncated)
    assert r.status_code == 415 and fake.calls == 0


async def test_participants_list_transcripts_without_audio_bytes(api):
    owner = await start_tx(api)
    provider = await join(api, owner)
    use(api, FakeSarvam())
    await upload_audio(api, owner)
    await api.post(
        f"{API}/transactions/{owner['transaction_id']}/evidence",
        data={"kind": "text", "text": "service 300"},
        headers=bearer(owner["owner_token"]),
    )
    r = await api.get(
        f"{API}/transactions/{owner['transaction_id']}/evidence", headers=bearer(provider["session_token"])
    )
    assert r.status_code == 200
    items = r.json()["evidence"]
    assert [e["kind"] for e in items] == ["audio", "text"]
    assert items[0]["source_text"] == "keyboard 1500 service 300" and "content" not in items[0]
