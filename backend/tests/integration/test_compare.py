from app.models import Transaction
from app.services import ocr as ocr_mod
from tests.conftest import bearer, confirmed_quote, png_bytes
from tests.integration.test_bills import FakeDocAI

API = "/api/v1"


class FakeAll(FakeDocAI):
    def __init__(self, result=None, prism=None):
        super().__init__(result=result or FakeDocAI().result)
        self.prism = prism or {}
        self.decisions = 0

    async def decide(self, state, questions):
        self.decisions += 1
        label = state["bill_line"]
        choice, conf = self.prism.get(label, ("none", 0.95))
        return {"match": {"type": "choice", "choice": choice, "confidence": conf, "probabilities": {}}}


async def reviewed_bill(api, monkeypatch, fake):
    monkeypatch.setattr(ocr_mod, "POLL_EVERY_S", 0)
    owner, provider, v = await confirmed_quote(api)
    api._transport.app.state.sarvam = fake
    tx = owner["transaction_id"]
    r = await api.post(
        f"{API}/transactions/{tx}/bills",
        data={"approved_version_id": v["id"], "consent": "true", "consent_version": "v1"},
        files={"file": ("bill.png", png_bytes(), "image/png")},
        headers=bearer(owner["owner_token"]),
    )
    bill_id = r.json()["bill_id"]
    cand = (await api.get(f"{API}/bills/{bill_id}", headers=bearer(owner["owner_token"]))).json()["candidate"]
    rv = await api.post(
        f"{API}/bills/{bill_id}/review",
        json={"bill": {"lines": cand["lines"], "printed_total_paise": cand["printed_total_paise"]}},
        headers=bearer(owner["owner_token"]),
    )
    assert rv.status_code == 200, rv.text
    return owner, provider, v, bill_id


async def test_extra_cleaning_is_found_and_transaction_needs_clarification(api, db, monkeypatch):
    owner, provider, v, bill_id = await reviewed_bill(api, monkeypatch, FakeAll())
    h = bearer(provider["session_token"])
    r = await api.post(f"{API}/bills/{bill_id}/compare", json={}, headers=h)
    assert r.status_code == 200, r.text
    c = r.json()
    assert [row["status"] for row in c["rows"]] == ["MATCHED", "MATCHED", "EXTRA"]
    assert (
        c["delta_paise"] == 40000
        and c["approved_total_paise"] == 180000
        and c["billed_total_paise"] == 220000
    )
    tx = await db.get(Transaction, owner["transaction_id"])
    assert tx.state == "NEEDS_CLARIFICATION"
    again = (await api.post(f"{API}/bills/{bill_id}/compare", json={}, headers=h)).json()
    assert again["id"] == c["id"]  # same inputs, same immutable comparison


async def test_prism_suggests_a_mapping_for_differently_worded_lines(api, monkeypatch):
    result = {
        "line_items": [
            {"description": "KB swap (new part)", "amount": 1500},
            {"description": "service", "amount": 300},
        ],
        "total_amount": 1800,
    }
    fake = FakeAll(result=result, prism={"KB swap (new part)": ("l1", 0.97)})
    owner, provider, v, bill_id = await reviewed_bill(api, monkeypatch, fake)
    m = (await api.get(f"{API}/bills/{bill_id}/mapping", headers=bearer(owner["owner_token"]))).json()
    first = m["proposals"][0]
    assert first["quote_line_id"] == "l1" and first["method"] == "prism" and first["needs_review"] is False
    # The person accepts the suggestion; arithmetic is done by code.
    c = (
        await api.post(
            f"{API}/bills/{bill_id}/compare",
            json={"mappings": [{"bill_line_id": "b1", "quote_line_id": "l1"}]},
            headers=bearer(owner["owner_token"]),
        )
    ).json()
    assert [row["status"] for row in c["rows"]] == ["MATCHED", "MATCHED"] and c["resolved"] is True


async def test_duplicate_mapping_and_unknown_lines_are_rejected(api, monkeypatch):
    owner, _, v, bill_id = await reviewed_bill(api, monkeypatch, FakeAll())
    h = bearer(owner["owner_token"])
    dup = {
        "mappings": [
            {"bill_line_id": "b1", "quote_line_id": "l1"},
            {"bill_line_id": "b2", "quote_line_id": "l1"},
        ]
    }
    assert (await api.post(f"{API}/bills/{bill_id}/compare", json=dup, headers=h)).json()[
        "code"
    ] == "DUPLICATE_MAPPING"
    bad = {"mappings": [{"bill_line_id": "b9", "quote_line_id": "l1"}]}
    assert (await api.post(f"{API}/bills/{bill_id}/compare", json=bad, headers=h)).status_code == 422


async def test_unreviewed_bill_cannot_be_compared(api, monkeypatch):
    monkeypatch.setattr(ocr_mod, "POLL_EVERY_S", 0)
    owner, _, v = await confirmed_quote(api)
    api._transport.app.state.sarvam = FakeAll()
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/bills",
        data={"approved_version_id": v["id"], "consent": "true", "consent_version": "v1"},
        files={"file": ("bill.png", png_bytes(), "image/png")},
        headers=bearer(owner["owner_token"]),
    )
    c = await api.post(
        f"{API}/bills/{r.json()['bill_id']}/compare", json={}, headers=bearer(owner["owner_token"])
    )
    assert c.status_code == 409 and c.json()["code"] == "BILL_NOT_REVIEWED"


async def test_other_transaction_cannot_read_comparisons(api, monkeypatch):
    owner, _, v, bill_id = await reviewed_bill(api, monkeypatch, FakeAll())
    c = (
        await api.post(f"{API}/bills/{bill_id}/compare", json={}, headers=bearer(owner["owner_token"]))
    ).json()
    other, _, _ = await confirmed_quote(api)
    assert (
        await api.get(f"{API}/comparisons/{c['id']}", headers=bearer(other["owner_token"]))
    ).status_code == 404


async def test_two_lines_claiming_one_item_always_need_review(api, monkeypatch):
    # Seen live: Prism matched "Carbon brush" to the motor line at 0.908, above the pre-fill threshold.
    result = {
        "line_items": [
            {"description": "KB swap (new part)", "amount": 1500},
            {"description": "Carbon brush", "amount": 150},
            {"description": "service", "amount": 300},
        ],
        "total_amount": 1950,
    }
    fake = FakeAll(result=result, prism={"KB swap (new part)": ("l1", 0.95), "Carbon brush": ("l1", 0.97)})
    owner, provider, v, bill_id = await reviewed_bill(api, monkeypatch, fake)
    m = (await api.get(f"{API}/bills/{bill_id}/mapping", headers=bearer(owner["owner_token"]))).json()
    on_l1 = [p for p in m["proposals"] if p["quote_line_id"] == "l1"]
    assert len(on_l1) == 2 and all(p["needs_review"] for p in on_l1)
