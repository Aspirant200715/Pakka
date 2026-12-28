from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.models import Job
from app.services import ocr as ocr_mod
from tests.conftest import NoopVoice, bearer, confirmed_quote, make_draft, png_bytes, propose, start_tx

API = "/api/v1"
RESULT = {
    "line_items": [
        {"description": "Keyboard replacement", "amount": 1500},
        {"description": "Service charge", "amount": 300},
        {"description": "Cleaning", "amount": 400},
    ],
    "total_amount": 2200,
}


class FakeDocAI(NoopVoice):
    def __init__(self, statuses=("running", "completed"), result=RESULT):
        self.submits = 0
        self.statuses = list(statuses)
        self.result = result

    async def docai_extract(self, document, *, filename, mime, schema, language, instructions=None):
        self.submits += 1
        return "docai-job-1"

    async def docai_status(self, job_id):
        return {"status": self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]}

    async def docai_results(self, job_id):
        return {"result": self.result}


def fast(monkeypatch, wait=5.0):
    monkeypatch.setattr(ocr_mod, "POLL_EVERY_S", 0)
    monkeypatch.setattr(ocr_mod, "MAX_WAIT_S", wait)


async def upload(api, who_token, tx, version_id, data=None, **form):
    fields = {"approved_version_id": version_id, "consent": "true", "consent_version": "v1", **form}
    return await api.post(
        f"{API}/transactions/{tx}/bills",
        data=fields,
        files={"file": ("bill.png", data if data is not None else png_bytes(), "image/png")},
        headers=bearer(who_token),
    )


async def test_bill_is_read_into_a_reviewable_candidate(api, monkeypatch):
    fast(monkeypatch)
    owner, provider, v = await confirmed_quote(api)
    fake = FakeDocAI()
    api._transport.app.state.sarvam = fake
    r = await upload(api, owner["owner_token"], owner["transaction_id"], v["id"])
    assert r.status_code == 202, r.text
    bill = (
        await api.get(f"{API}/bills/{r.json()['bill_id']}", headers=bearer(provider["session_token"]))
    ).json()
    assert bill["state"] == "NEEDS_REVIEW"
    assert [line["line_paise"] for line in bill["candidate"]["lines"]] == [150000, 30000, 40000]
    assert bill["total_paise"] == 220000 and fake.submits == 1
    job = (await api.get(f"{API}/jobs/{r.json()['job_id']}", headers=bearer(owner["owner_token"]))).json()
    assert job["state"] == "SUCCEEDED"


async def test_upload_needs_confirmed_version_consent_and_a_real_document(api, monkeypatch):
    fast(monkeypatch)
    owner = await start_tx(api)
    api._transport.app.state.sarvam = FakeDocAI()
    await make_draft(api, owner)
    v = (await propose(api, owner)).json()
    tx = owner["transaction_id"]
    r = await upload(api, owner["owner_token"], tx, v["id"])
    assert r.status_code == 409 and r.json()["code"] == "VERSION_NOT_APPROVED"
    owner2, _, v2 = await confirmed_quote(api)
    tx2 = owner2["transaction_id"]
    assert (await upload(api, owner2["owner_token"], tx2, v2["id"], consent="false")).status_code == 422
    assert (await upload(api, owner2["owner_token"], tx2, v2["id"], data=b"<html>")).status_code == 415
    pdf = b"%PDF-1.4\n" + b"<< /Type /Page >>\n" * 4 + b"<< /Type /Pages >>"
    r = await upload(api, owner2["owner_token"], tx2, v2["id"], data=pdf)
    assert r.status_code == 413 and r.json()["code"] == "TOO_MANY_PAGES"


async def test_foreign_version_is_404(api, monkeypatch):
    fast(monkeypatch)
    owner, _, v = await confirmed_quote(api)
    other, _, _ = await confirmed_quote(api)
    api._transport.app.state.sarvam = FakeDocAI()
    r = await upload(api, other["owner_token"], other["transaction_id"], v["id"])
    assert r.status_code == 404


async def test_restart_resumes_polling_without_resubmitting(api, db, monkeypatch):
    fast(monkeypatch, wait=0.05)
    owner, _, v = await confirmed_quote(api)
    stuck = FakeDocAI(statuses=("running",))
    api._transport.app.state.sarvam = stuck
    r = await upload(api, owner["owner_token"], owner["transaction_id"], v["id"])
    job_id = r.json()["job_id"]
    job = await db.get(Job, job_id)
    assert job.state == "SUBMITTED" and job.provider_job_id == "docai-job-1"
    # Crash: the lease lapses. A new process resumes the known provider job.
    await db.execute(
        update(Job).where(Job.id == job_id).values(lease_until=datetime.now(UTC) - timedelta(seconds=1))
    )
    await db.commit()
    fast(monkeypatch)
    resumed = FakeDocAI(statuses=("completed",))
    api._transport.app.state.sarvam = resumed
    await api.get(f"{API}/jobs/{job_id}", headers=bearer(owner["owner_token"]))
    db.expire_all()
    job = await db.get(Job, job_id)
    assert job.state == "SUCCEEDED"
    assert stuck.submits == 1 and resumed.submits == 0


async def test_human_review_sets_provenance_and_late_ocr_never_overwrites(api, db, monkeypatch):
    fast(monkeypatch, wait=0.05)
    owner, provider, v = await confirmed_quote(api)
    api._transport.app.state.sarvam = FakeDocAI(statuses=("running",))
    r = await upload(api, owner["owner_token"], owner["transaction_id"], v["id"])
    bill_id = r.json()["bill_id"]
    manual = {
        "lines": [
            {
                "id": "b1",
                "label": "Keyboard replacement",
                "quantity": 1,
                "unit_paise": 150000,
                "line_paise": 150000,
            },
            {"id": "b2", "label": "Cleaning", "quantity": 1, "unit_paise": 40000, "line_paise": 40000},
        ],
        "printed_total_paise": 190000,
    }
    rv = await api.post(
        f"{API}/bills/{bill_id}/review", json={"bill": manual}, headers=bearer(provider["session_token"])
    )
    assert rv.status_code == 200, rv.text
    body = rv.json()
    assert body["state"] == "REVIEWED" and body["total_paise"] == 190000
    assert body["reviewed"]["lines"][0]["provenance"]["source"] == "human"
    assert body["reviewed"]["lines"][0]["provenance"]["role"] == "provider"
    # The OCR finishes later: the reviewed bill stays exactly as the person entered it.
    await db.execute(
        update(Job)
        .where(Job.id == r.json()["job_id"])
        .values(lease_until=datetime.now(UTC) - timedelta(seconds=1))
    )
    await db.commit()
    fast(monkeypatch)
    api._transport.app.state.sarvam = FakeDocAI(statuses=("completed",))
    await api.get(f"{API}/jobs/{r.json()['job_id']}", headers=bearer(owner["owner_token"]))
    after = (await api.get(f"{API}/bills/{bill_id}", headers=bearer(owner["owner_token"]))).json()
    assert after["state"] == "REVIEWED" and after["total_paise"] == 190000 and after["candidate"] is None


async def test_invalid_review_values_are_422(api, monkeypatch):
    fast(monkeypatch)
    owner, _, v = await confirmed_quote(api)
    api._transport.app.state.sarvam = FakeDocAI()
    bill_id = (await upload(api, owner["owner_token"], owner["transaction_id"], v["id"])).json()["bill_id"]
    bad = {"lines": [{"id": "b1", "label": "x", "quantity": 2, "unit_paise": 100, "line_paise": 100}]}
    r = await api.post(
        f"{API}/bills/{bill_id}/review", json={"bill": bad}, headers=bearer(owner["owner_token"])
    )
    assert r.status_code == 422 and r.json()["code"] == "INVALID_BILL"
