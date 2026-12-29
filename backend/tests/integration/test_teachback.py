import asyncio
import uuid

from sqlalchemy import func, select

from app.models import TeachbackAttempt, TeachbackChallenge
from app.services.sarvam import SarvamError, Transcript
from tests.conftest import CONSENT, NoopVoice, approve, bearer, join, make_draft, propose
from tests.integration.test_evidence import wav


def wav_bytes() -> bytes:
    return wav(2.0)


API = "/api/v1"


class FakeSarvam(NoopVoice):
    """Saaras returns `heard`; Sarvam 105B points at `pointer` (or fails when pointer is an exception)."""

    def __init__(self):
        self.heard = ""
        self.pointer: str | Exception = ""
        self.stt_error: SarvamError | None = None
        self.calls = 0

    async def transcribe(self, audio, *, filename, mime, language=None, mode="transcribe"):
        if self.stt_error:
            raise self.stt_error
        return Transcript(text=self.heard, language_code=language, request_id=None)

    async def chat_json(self, messages, *, schema_name, schema, temperature=0):
        self.calls += 1
        if isinstance(self.pointer, Exception):
            raise self.pointer
        return {"amount_text": self.pointer, "approximate": False}


async def ready(api, *, teachback=True):
    fake = FakeSarvam()
    api._transport.app.state.sarvam = fake
    r = await api.post(
        f"{API}/transactions",
        json={"owner_role": "customer", "owner_lang": "bn-IN", "consent": CONSENT, "teachback": teachback},
    )
    owner = r.json()
    provider = await join(api, owner)
    await make_draft(api, owner)  # total ₹1,800
    v = (await propose(api, owner)).json()
    return fake, owner, provider, v


async def start(api, token, v, **body):
    r = await api.post(f"{API}/versions/{v['id']}/teachback", json=body, headers=bearer(token))
    assert r.status_code == 200, r.text
    return r.json()


async def say(api, token, cid, *, text=None, audio=None, key=None):
    headers = {**bearer(token), "Idempotency-Key": key or f"tb-{uuid.uuid4()}"}
    if audio is not None:
        return await api.post(
            f"{API}/teachback/{cid}/attempts",
            data={"consent": "true", "consent_version": "v1"},
            files={"file": ("a.wav", audio, "audio/wav")},
            headers=headers,
        )
    return await api.post(f"{API}/teachback/{cid}/attempts", data={"answer_text": text}, headers=headers)


async def test_off_by_default_and_never_asked_of_the_technician(api):
    fake, owner, provider, v = await ready(api, teachback=False)
    assert (await start(api, owner["owner_token"], v)) == {"required": False, "challenges": []}
    assert (await approve(api, owner["owner_token"], v)).status_code == 200

    fake, owner, provider, v = await ready(api)
    assert (await start(api, provider["session_token"], v))["required"] is False
    assert (await approve(api, provider["session_token"], v)).status_code == 200


async def test_customer_cannot_confirm_until_the_total_is_said_back(api):
    fake, owner, provider, v = await ready(api)
    blocked = await approve(api, owner["owner_token"], v)
    assert blocked.status_code == 409 and blocked.json()["code"] == "TEACHBACK_REQUIRED"

    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    assert q["field"] == "total" and q["prompt_lang"] == "bn-IN" and q["status"] == "OPEN"
    assert "1800" not in q["prompt"] and "1,800" not in q["prompt"] and "১৮০০" not in q["prompt"]


async def test_wrong_spoken_amount_then_correction_then_confirm(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]

    fake.heard, fake.pointer = "আমি ২২০০ টাকা দেব", "২২০০ টাকা"
    wrong = await say(api, owner["owner_token"], q["id"], audio=wav_bytes())
    assert wrong.status_code == 200, wrong.text
    body = wrong.json()
    assert body["status"] == "RETRY" and body["last"]["result"] == "CONFLICT"
    assert body["last"]["heard_paise"] == 220000 and body["last"]["agreed_paise"] == 180000
    assert (await approve(api, owner["owner_token"], v)).json()["code"] == "TEACHBACK_REQUIRED"

    fake.heard, fake.pointer = "১৮০০ টাকা", "১৮০০ টাকা"
    right = (await say(api, owner["owner_token"], q["id"], audio=wav_bytes())).json()
    assert right["status"] == "PASSED" and right["last"]["result"] == "MATCH"
    assert right["last"]["agreed_paise"] is None  # only shown to explain a wrong answer
    assert (await approve(api, owner["owner_token"], v)).status_code == 200


async def test_number_words_and_typed_answers(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v, lang="hi-IN"))["challenges"][0]
    assert q["prompt_lang"] == "hi-IN"
    fake.pointer = "एक हज़ार आठ सौ रुपये"
    r = (await say(api, owner["owner_token"], q["id"], text="हमने एक हज़ार आठ सौ रुपये तय किए")).json()
    assert r["status"] == "PASSED" and r["last"]["heard_paise"] == 180000


async def test_hedged_or_unreadable_answers_are_never_accepted(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    fake.pointer = "1800"
    hedged = (await say(api, owner["owner_token"], q["id"], text="around 1800 I think")).json()
    assert hedged["status"] == "RETRY" and hedged["last"]["result"] == "APPROXIMATE"
    fake.pointer = ""
    vague = (await say(api, owner["owner_token"], q["id"], text="whatever he said")).json()
    assert vague["last"]["result"] == "UNKNOWN"
    # The model's pointer is ignored when those words are not in the answer.
    fake.pointer = "1800"
    invented = (await say(api, owner["owner_token"], q["id"], text="two thousand two hundred")).json()
    assert invented["last"]["result"] == "CONFLICT" and invented["last"]["heard_paise"] == 220000


async def test_model_failure_falls_back_to_reading_the_answer(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    fake.pointer = SarvamError("SARVAM_BAD_JSON", "bad")
    r = (await say(api, owner["owner_token"], q["id"], text="1800 rupees")).json()
    assert r["status"] == "PASSED"


async def test_review_together_only_after_two_wrong_answers_and_recorded_as_manual(api, db):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    url = f"{API}/teachback/{q['id']}/review-together"
    h = bearer(owner["owner_token"])
    assert (await api.post(url, json={"confirm": True}, headers=h)).json()["code"] == "TEACHBACK_NOT_ELIGIBLE"
    for _ in range(2):
        await say(api, owner["owner_token"], q["id"], text="2200")
    view = (await api.get(f"{API}/teachback/{q['id']}", headers=h)).json()
    assert view["can_review_together"] is True
    r = await api.post(url, json={"confirm": True}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "MANUAL_REVIEWED"
    assert (await approve(api, owner["owner_token"], v)).status_code == 200


async def test_attempts_are_capped(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    for _ in range(4):
        assert (await say(api, owner["owner_token"], q["id"], text="2200")).status_code == 200
    r = await say(api, owner["owner_token"], q["id"], text="1800")
    assert r.status_code == 409 and r.json()["code"] == "ATTEMPTS_EXHAUSTED"


async def test_only_the_person_asked_can_answer(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    r = await say(api, provider["session_token"], q["id"], text="1800")
    assert r.status_code == 403
    assert (
        await api.get(f"{API}/teachback/{q['id']}/audio", headers=bearer(provider["session_token"]))
    ).status_code == 403


async def test_a_revised_quote_needs_its_own_answer(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    assert (await say(api, owner["owner_token"], q["id"], text="1800")).json()["status"] == "PASSED"

    await make_draft(api, owner, service_paise=40000)  # total now ₹1,900
    v2 = (await propose(api, owner, expected=v["id"])).json()
    late = await say(api, owner["owner_token"], q["id"], text="1800")
    assert late.status_code == 409  # already passed for the old version, never carried over
    assert (await approve(api, owner["owner_token"], v2)).json()["code"] == "TEACHBACK_REQUIRED"
    q2 = (await start(api, owner["owner_token"], v2))["challenges"][0]
    assert q2["id"] != q["id"]
    old_answer = (await say(api, owner["owner_token"], q2["id"], text="1800")).json()
    assert old_answer["last"]["result"] == "CONFLICT" and old_answer["last"]["agreed_paise"] == 190000


async def test_a_speech_service_failure_does_not_use_up_a_try(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    fake.stt_error = SarvamError("SARVAM_TIMEOUT", "slow", retryable=True)
    r = await say(api, owner["owner_token"], q["id"], audio=wav_bytes())
    assert r.status_code == 503 and r.json()["status"] == "OPEN" and r.json()["attempts"] == 0


async def test_same_key_is_one_attempt(api, db):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    first = await say(api, owner["owner_token"], q["id"], text="2200", key="tb-same-key-1")
    again = await say(api, owner["owner_token"], q["id"], text="2200", key="tb-same-key-1")
    assert first.json() == again.json()
    count = select(func.count()).select_from(TeachbackAttempt)
    assert await db.scalar(count) == 1


async def test_concurrent_answers_never_double_count(api, db):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    results = await asyncio.gather(*(say(api, owner["owner_token"], q["id"], text="2200") for _ in range(3)))
    ok = [r for r in results if r.status_code == 200]
    assert ok and all(r.status_code in (200, 409) for r in results)
    c = await db.get(TeachbackChallenge, uuid.UUID(q["id"]))
    await db.refresh(c)
    attempts = await db.scalar(select(func.count()).select_from(TeachbackAttempt))
    assert c.attempts == attempts == len(ok)


async def test_recording_needs_consent(api):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    r = await api.post(
        f"{API}/teachback/{q['id']}/attempts",
        files={"file": ("a.wav", wav_bytes(), "audio/wav")},
        headers={**bearer(owner["owner_token"]), "Idempotency-Key": "tb-no-consent"},
    )
    assert r.status_code == 422 and r.json()["code"] == "CONSENT_REQUIRED"


async def test_deleting_the_transaction_clears_answers(api, db):
    fake, owner, provider, v = await ready(api)
    q = (await start(api, owner["owner_token"], v))["challenges"][0]
    await say(api, owner["owner_token"], q["id"], text="I will pay 2200")
    r = await api.delete(
        f"{API}/transactions/{owner['transaction_id']}", headers=bearer(owner["owner_token"])
    )
    assert r.status_code in (200, 204), r.text
    row = await db.scalar(select(TeachbackAttempt))
    await db.refresh(row)
    assert row.answer_text is None and row.normalized is None
