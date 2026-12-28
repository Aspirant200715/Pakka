import asyncio

from sqlalchemy import func, select

from app.models import Approval, AuditEvent, Transaction
from tests.conftest import NoopVoice, approve, bearer, join, make_draft, propose, seen, start_tx

API = "/api/v1"


async def ready(api):
    api._transport.app.state.sarvam = NoopVoice()
    owner = await start_tx(api)
    provider = await join(api, owner)
    await make_draft(api, owner)
    v = (await propose(api, owner)).json()
    return owner, provider, v


async def test_one_approval_is_partial_two_confirm(api):
    owner, provider, v = await ready(api)
    a = await approve(api, owner["owner_token"], v)
    assert a.status_code == 200, a.text
    assert a.json()["version_state"] == "PARTIALLY_CONFIRMED" and a.json()["approved_version_id"] is None
    b = await approve(api, provider["session_token"], v)
    assert b.json()["version_state"] == "CONFIRMED" and b.json()["approved_version_id"] == v["id"]
    assert b.json()["approved_roles"] == ["customer", "provider"]


async def test_simultaneous_approvals_confirm_exactly_once(api, db):
    owner, provider, v = await ready(api)
    # Warm the read-back so both requests race only on the approval itself.
    await seen(api, owner["owner_token"], v["id"])
    await seen(api, provider["session_token"], v["id"])
    results = await asyncio.gather(
        approve(api, owner["owner_token"], v, key="c-approve-1"),
        approve(api, provider["session_token"], v, key="p-approve-1"),
    )
    assert all(r.status_code == 200 for r in results), [r.text for r in results]
    assert (
        await db.scalar(select(func.count()).select_from(Approval).where(Approval.version_id == v["id"])) == 2
    )
    confirmed = select(func.count()).select_from(AuditEvent).where(AuditEvent.event_type == "confirmed")
    assert await db.scalar(confirmed) == 1
    tx = await db.get(Transaction, owner["transaction_id"])
    assert str(tx.approved_version_id) == v["id"] and tx.state == "CONFIRMED"


async def test_duplicate_same_role_is_one_logical_event(api, db):
    owner, provider, v = await ready(api)
    results = await asyncio.gather(
        *(approve(api, owner["owner_token"], v, key="dup-key-001") for _ in range(3))
    )
    assert {r.status_code for r in results} == {200}
    q = select(func.count()).select_from(AuditEvent).where(AuditEvent.event_type == "approved")
    assert await db.scalar(q) == 1


async def test_retry_with_new_key_is_harmless(api, db):
    owner, provider, v = await ready(api)
    assert (await approve(api, owner["owner_token"], v)).status_code == 200
    again = await approve(api, owner["owner_token"], v)
    assert again.status_code == 200
    assert await db.scalar(select(func.count()).select_from(Approval)) == 1


async def test_wrong_digest_is_409(api):
    owner, provider, v = await ready(api)
    r = await approve(api, owner["owner_token"], v, digest="0" * 64)
    assert r.status_code == 409 and r.json()["code"] == "DIGEST_MISMATCH"


async def test_must_have_opened_the_readback(api):
    owner, provider, v = await ready(api)
    r = await approve(api, owner["owner_token"], v, shown_content_hash="a" * 64)
    assert r.status_code == 409 and r.json()["code"] == "SHOWN_CONTENT_UNKNOWN"


async def test_confirm_must_be_explicit(api):
    owner, provider, v = await ready(api)
    r = await approve(api, owner["owner_token"], v, confirm=False)
    assert r.status_code == 422


async def test_approving_a_superseded_version_is_409(api):
    owner, provider, v1 = await ready(api)
    hash_v1 = await seen(api, provider["session_token"], v1["id"])
    await propose(api, owner, expected=v1["id"], reason="price change")
    r = await approve(api, provider["session_token"], v1, shown_content_hash=hash_v1)
    assert r.status_code == 409 and r.json()["code"] == "STALE_VERSION"


async def test_revision_racing_an_approval_never_mixes_versions(api, db):
    owner, provider, v1 = await ready(api)
    await seen(api, provider["session_token"], v1["id"])
    approval, revision = await asyncio.gather(
        approve(api, provider["session_token"], v1, key="race-approve-1"),
        propose(api, owner, expected=v1["id"], key="race-revise-1", reason="change"),
    )
    tx = await db.get(Transaction, owner["transaction_id"])
    assert tx.approved_version_id is None  # one approval alone never confirms
    if approval.status_code == 200:
        assert approval.json()["version_state"] == "PARTIALLY_CONFIRMED"
    assert revision.status_code == 201
    assert str(tx.current_version_id) == revision.json()["id"]


async def test_other_transaction_cannot_approve(api):
    owner, provider, v = await ready(api)
    other = await start_tx(api)
    r = await api.post(
        f"{API}/versions/{v['id']}/approvals",
        json={
            "digest": v["sha256"],
            "shown_content_hash": "a" * 64,
            "confirm": True,
            "consent_version": "v1",
        },
        headers={**bearer(other["owner_token"]), "Idempotency-Key": "other-tx-0001"},
    )
    assert r.status_code == 404


async def test_clarification_does_not_change_frozen_version(api):
    owner, provider, v = await ready(api)
    h = bearer(provider["session_token"])
    r = await api.post(
        f"{API}/versions/{v['id']}/clarifications",
        json={"field": "l2", "reason": "service was 200"},
        headers=h,
    )
    assert r.status_code == 201
    listed = (await api.get(f"{API}/transactions/{owner['transaction_id']}/clarifications", headers=h)).json()
    assert listed["count"] == 1 and listed["clarifications"][0]["role"] == "provider"
    after = (await api.get(f"{API}/versions/{v['id']}", headers=h)).json()
    assert after["sha256"] == v["sha256"] and after["state"] == "PROPOSED"
