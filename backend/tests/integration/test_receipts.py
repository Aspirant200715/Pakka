from sqlalchemy import select, update

from app.models import Receipt
from tests.conftest import approve, bearer, confirmed_quote, join, make_draft, propose, start_tx
from tests.integration.test_compare import FakeAll, reviewed_bill

API = "/api/v1"
PUBLIC_KEYS = {"status", "kind", "scope", "version_no", "version_digest_prefix", "issued_on", "superseded"}


async def issue(api, token, tx):
    return await api.post(f"{API}/transactions/{tx}/receipts", headers=bearer(token))


async def check(api, receipt, code=None):
    public_id = receipt["verify_url"].split("/verify/")[1].split("#")[0]
    body = {} if code is None else {"check": code}
    return (await api.post(f"{API}/verify/{public_id}", json=body)).json()


async def test_no_receipt_before_both_confirm(api):
    owner = await start_tx(api)
    await join(api, owner)
    await make_draft(api, owner)
    await propose(api, owner)
    r = await issue(api, owner["owner_token"], owner["transaction_id"])
    assert r.status_code == 409 and r.json()["code"] == "NOT_CONFIRMED"


async def test_receipt_for_a_confirmed_quote_and_public_check(api):
    owner, provider, v = await confirmed_quote(api)
    r = await issue(api, owner["owner_token"], owner["transaction_id"])
    assert r.status_code == 200, r.text
    rec = r.json()
    assert rec["kind"] == "quote_confirmed" and rec["version_sha256"] == v["sha256"]
    assert rec["qr"].startswith("data:image/png;base64,") and rec["check"] in rec["verify_url"]
    # Both people get the same receipt; asking again does not create another.
    again = (await issue(api, provider["session_token"], owner["transaction_id"])).json()
    assert again["id"] == rec["id"]

    ok = await check(api, rec, rec["check"])
    assert ok["status"] == "VALID" and set(ok) == PUBLIC_KEYS
    assert ok["version_digest_prefix"] == v["sha256"][:12]
    # Nothing private in the public answer: no names, labels, amounts or ids.
    text = str(ok)
    assert "keyboard" not in text and "1800" not in text and "180000" not in text
    assert owner["transaction_id"] not in text and v["id"] not in text


async def test_wrong_code_tampered_record_unknown_id(api, db):
    owner, provider, v = await confirmed_quote(api)
    rec = (await issue(api, owner["owner_token"], owner["transaction_id"])).json()
    assert (await check(api, rec, "0" * 16))["status"] == "MISMATCH"
    assert (await api.post(f"{API}/verify/not-a-receipt", json={})).json() == {"status": "UNKNOWN"}

    # Someone edits the stored record (here: claims a later version); the signature no longer holds.
    row = await db.scalar(select(Receipt))
    await db.execute(
        update(Receipt).where(Receipt.id == row.id).values(payload={**row.payload, "version_no": 9})
    )
    await db.commit()
    assert (await check(api, rec, rec["check"]))["status"] == "MISMATCH"


async def test_deleted_transaction_revokes_the_receipt(api):
    owner, provider, v = await confirmed_quote(api)
    rec = (await issue(api, owner["owner_token"], owner["transaction_id"])).json()
    d = await api.delete(
        f"{API}/transactions/{owner['transaction_id']}", headers=bearer(owner["owner_token"])
    )
    assert d.status_code in (200, 204), d.text
    assert await check(api, rec, rec["check"]) == {"status": "REVOKED"}


async def test_other_transactions_cannot_read_or_issue(api):
    owner, provider, v = await confirmed_quote(api)
    other = await start_tx(api)
    r = await issue(api, other["owner_token"], owner["transaction_id"])
    assert r.status_code == 404
    lst = await api.get(
        f"{API}/transactions/{owner['transaction_id']}/receipts", headers=bearer(other["owner_token"])
    )
    assert lst.status_code == 404


async def test_a_matching_bill_gets_its_own_receipt(api, monkeypatch):
    result = {
        "line_items": [
            {"description": "keyboard replacement", "amount": 1500},
            {"description": "service", "amount": 300},
        ],
        "total_amount": 1800,
    }
    owner, provider, v, bill_id = await reviewed_bill(api, monkeypatch, FakeAll(result=result))
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    quote_receipt = (await issue(api, owner["owner_token"], tx)).json()  # before the comparison
    c = (await api.post(f"{API}/bills/{bill_id}/compare", json={}, headers=h)).json()
    assert c["resolved"] is True, c
    bill_receipt = (await issue(api, owner["owner_token"], tx)).json()
    assert bill_receipt["kind"] == "bill_matched" and bill_receipt["id"] != quote_receipt["id"]
    assert bill_receipt["comparison_sha256"]
    assert (await check(api, bill_receipt, bill_receipt["check"]))["kind"] == "bill_matched"
    listed = (await api.get(f"{API}/transactions/{tx}/receipts", headers=h)).json()["receipts"]
    assert {r["kind"] for r in listed} == {"quote_confirmed", "bill_matched"}


async def test_a_receipt_for_an_older_version_says_it_was_superseded(api):
    owner, provider, v1 = await confirmed_quote(api)
    old = (await issue(api, owner["owner_token"], owner["transaction_id"])).json()
    assert (await check(api, old, old["check"]))["superseded"] is False

    await make_draft(api, owner, service_paise=40000)
    v2 = (await propose(api, owner, expected=v1["id"])).json()
    assert (await approve(api, owner["owner_token"], v2)).status_code == 200
    assert (await approve(api, provider["session_token"], v2)).status_code == 200
    later = await check(api, old, old["check"])
    assert later["status"] == "VALID" and later["superseded"] is True  # genuine, but not the latest agreement
