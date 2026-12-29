from tests.conftest import bearer, join, start_tx

API = "/api/v1"
TEXT = "Keyboard replacement का ₹1500 और service charge ₹300, कल delivery, 3 महीने warranty."
RAW = {
    "items": [
        {
            "label": "keyboard replacement",
            "quantity": 1,
            "amount_text": "₹1500",
            "amount_inr": 1500,
            "is_unit_price": False,
            "is_estimate": False,
            "source_quote": "Keyboard replacement का ₹1500",
        },
        {
            "label": "service charge",
            "quantity": 1,
            "amount_text": "₹300",
            "amount_inr": 300,
            "is_unit_price": False,
            "is_estimate": False,
            "source_quote": "service charge ₹300",
        },
    ],
    "tax": {"inclusive": None, "amount_text": "", "amount_inr": None},
    "declared_total": {"amount_text": "", "amount_inr": None},
    "discount": {"amount_text": "", "amount_inr": None},
    "delivery": {"phrase": "कल", "relative_days": 1, "absolute_date": ""},
    "warranty": {"value": 3, "unit": "months", "source_quote": "3 महीने warranty"},
}


class FakeLLM:
    def __init__(self):
        self.calls = 0
        from app.config import Settings

        self.settings = Settings(_env_file=None)

    async def aclose(self):
        pass

    async def chat_json(self, messages, *, schema_name, schema, **kw):
        self.calls += 1
        assert TEXT in messages[-1]["content"]
        return RAW


async def typed(api, owner, text=TEXT):
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/evidence",
        data={"kind": "text", "text": text},
        headers=bearer(owner["owner_token"]),
    )
    return r.json()["evidence_id"]


async def extract(api, owner, fake):
    api._transport.app.state.sarvam = fake
    ev = await typed(api, owner)
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    r = await api.post(f"{API}/transactions/{tx}/extractions", json={"evidence_id": ev}, headers=h)
    assert r.status_code == 202, r.text
    job = (await api.get(f"{API}/jobs/{r.json()['job_id']}", headers=h)).json()
    assert job["state"] == "SUCCEEDED", job
    return ev


async def test_extraction_creates_grounded_draft(api):
    owner = await start_tx(api)
    fake = FakeLLM()
    await extract(api, owner, fake)
    r = await api.get(
        f"{API}/transactions/{owner['transaction_id']}/draft", headers=bearer(owner["owner_token"])
    )
    assert r.status_code == 200
    body = r.json()
    d = body["draft"]
    assert d["computed_total_paise"] == 180000
    assert [i["provenance"]["source"] for i in d["items"]] == ["ai", "ai"]
    assert d["items"][0]["evidence"][0]["quote"] == "Keyboard replacement का ₹1500"
    assert "tax_inclusive" in d["unknown_fields"]
    assert body["meta"]["edited"] is False and fake.calls == 1


async def test_repeat_extraction_is_deduplicated(api):
    owner = await start_tx(api)
    fake = FakeLLM()
    ev = await extract(api, owner, fake)
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/extractions",
        json={"evidence_id": ev},
        headers=bearer(owner["owner_token"]),
    )
    assert r.status_code == 202 and fake.calls == 1


async def test_only_owner_can_extract_or_read_draft(api):
    owner = await start_tx(api)
    provider = await join(api, owner)
    ev = await typed(api, owner)
    tx, h = owner["transaction_id"], bearer(provider["session_token"])
    assert (
        await api.post(f"{API}/transactions/{tx}/extractions", json={"evidence_id": ev}, headers=h)
    ).status_code == 403
    assert (await api.get(f"{API}/transactions/{tx}/draft", headers=h)).status_code == 403


async def test_owner_edit_marks_human_provenance_and_recomputes_total(api):
    owner = await start_tx(api)
    await extract(api, owner, FakeLLM())
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    cur = (await api.get(f"{API}/transactions/{tx}/draft", headers=h)).json()
    draft = cur["draft"]
    draft["items"][1].update(unit_paise=40000, line_paise=40000, provenance={"source": "ai"})
    draft["tax_inclusive"] = True
    draft["computed_total_paise"] = 1  # client totals are ignored
    r = await api.post(
        f"{API}/transactions/{tx}/draft",
        json={"draft": draft, "expected_lock_version": cur["lock_version"]},
        headers=h,
    )
    assert r.status_code == 200, r.text
    d = r.json()["draft"]
    assert d["computed_total_paise"] == 190000
    assert d["items"][0]["provenance"]["source"] == "ai"
    assert (
        d["items"][1]["provenance"]["source"] == "human" and d["items"][1]["provenance"]["role"] == "customer"
    )
    assert "tax_inclusive" not in d["unknown_fields"]
    assert r.json()["meta"]["edited"] is True


async def test_stale_draft_save_is_409(api):
    owner = await start_tx(api)
    await extract(api, owner, FakeLLM())
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    cur = (await api.get(f"{API}/transactions/{tx}/draft", headers=h)).json()
    body = {"draft": cur["draft"], "expected_lock_version": cur["lock_version"]}
    assert (await api.post(f"{API}/transactions/{tx}/draft", json=body, headers=h)).status_code == 200
    r = await api.post(f"{API}/transactions/{tx}/draft", json=body, headers=h)
    assert r.status_code == 409 and r.json()["code"] == "STALE_DRAFT"


async def test_forged_evidence_span_is_rejected(api):
    owner = await start_tx(api)
    await extract(api, owner, FakeLLM())
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    cur = (await api.get(f"{API}/transactions/{tx}/draft", headers=h)).json()
    cur["draft"]["items"][0]["evidence"][0]["quote"] = "Keyboard replacement का ₹900"
    r = await api.post(
        f"{API}/transactions/{tx}/draft",
        json={"draft": cur["draft"], "expected_lock_version": cur["lock_version"]},
        headers=h,
    )
    assert r.status_code == 422 and r.json()["code"] == "INVALID_EVIDENCE_SPAN"


async def test_negative_or_broken_amounts_are_rejected(api):
    owner = await start_tx(api)
    await extract(api, owner, FakeLLM())
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    cur = (await api.get(f"{API}/transactions/{tx}/draft", headers=h)).json()
    cur["draft"]["items"][0].update(unit_paise=-1, line_paise=-1)
    r = await api.post(
        f"{API}/transactions/{tx}/draft",
        json={"draft": cur["draft"], "expected_lock_version": cur["lock_version"]},
        headers=h,
    )
    assert r.status_code == 422 and r.json()["code"] == "INVALID_DRAFT"


async def test_extraction_waits_for_transcript(api, db):
    from app.models import Evidence

    owner = await start_tx(api)
    ev_id = await typed(api, owner)
    ev = await db.get(Evidence, ev_id)
    ev.source_text = None
    await db.commit()
    api._transport.app.state.sarvam = FakeLLM()
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/extractions",
        json={"evidence_id": ev_id},
        headers=bearer(owner["owner_token"]),
    )
    assert r.status_code == 409 and r.json()["code"] == "TRANSCRIPT_PENDING"


async def test_unexpected_crash_does_not_leave_job_running(api):
    class Broken(FakeLLM):
        async def chat_json(self, *a, **k):
            raise RuntimeError("bug")

    owner = await start_tx(api)
    api._transport.app.state.sarvam = Broken()
    ev = await typed(api, owner)
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    job_id = (
        await api.post(f"{API}/transactions/{tx}/extractions", json={"evidence_id": ev}, headers=h)
    ).json()["job_id"]
    job = (await api.get(f"{API}/jobs/{job_id}", headers=h)).json()
    assert job["state"] == "UNKNOWN_SUBMISSION" and job["error_code"] == "INTERNAL_ERROR"


async def test_cut_off_reply_is_retried_once_with_a_different_sample(api):
    from app.services.sarvam import SarvamError

    class LoopsOnce(FakeLLM):
        temps: list = []

        async def chat_json(self, messages, *, schema_name, schema, **kw):
            self.temps.append(kw.get("temperature", 0))
            if len(self.temps) == 1:
                raise SarvamError("SARVAM_TRUNCATED", "cut off")
            return RAW

    fake = LoopsOnce()
    await extract(api, await start_tx(api), fake)
    assert fake.temps == [0, 0.3]


async def test_other_model_errors_are_not_retried(api):
    from app.services.sarvam import SarvamError

    class Refuses(FakeLLM):
        calls = 0

        async def chat_json(self, *a, **k):
            type(self).calls += 1
            raise SarvamError("SARVAM_BAD_RESPONSE", "no content")

    owner = await start_tx(api)
    api._transport.app.state.sarvam = Refuses()
    ev = await typed(api, owner)
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    job_id = (
        await api.post(f"{API}/transactions/{tx}/extractions", json={"evidence_id": ev}, headers=h)
    ).json()["job_id"]
    job = (await api.get(f"{API}/jobs/{job_id}", headers=h)).json()
    assert job["state"] == "FAILED" and Refuses.calls == 1
