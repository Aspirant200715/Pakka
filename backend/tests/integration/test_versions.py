import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.conftest import bearer, join, make_draft, propose, start_tx

API = "/api/v1"


async def test_propose_freezes_terms_with_digest(api):
    owner = await start_tx(api)
    await make_draft(api, owner)
    r = await propose(api, owner)
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["version_no"] == 1 and v["state"] == "PROPOSED" and v["is_current"]
    assert v["terms"]["computed_total_paise"] == 180000 and len(v["sha256"]) == 64
    assert "evidence" not in str(v["terms"])  # evidence is an annotation, not a term


async def test_counterparty_sees_the_same_frozen_version(api):
    owner = await start_tx(api)
    provider = await join(api, owner)
    await make_draft(api, owner)
    v = (await propose(api, owner)).json()
    r = await api.get(f"{API}/versions/{v['id']}", headers=bearer(provider["session_token"]))
    assert r.status_code == 200 and r.json()["sha256"] == v["sha256"]
    other = await start_tx(api)
    assert (
        await api.get(f"{API}/versions/{v['id']}", headers=bearer(other["owner_token"]))
    ).status_code == 404


async def test_only_owner_can_propose(api):
    owner = await start_tx(api)
    provider = await join(api, owner)
    await make_draft(api, owner)
    r = await propose(api, {**owner, "owner_token": provider["session_token"]})
    assert r.status_code == 403


async def test_stale_expected_version_is_409(api):
    owner = await start_tx(api)
    await make_draft(api, owner)
    v1 = (await propose(api, owner)).json()
    assert (await propose(api, owner, expected=None)).status_code == 409
    v2 = await propose(api, owner, expected=v1["id"], reason="price corrected")
    assert v2.status_code == 201 and v2.json()["parent_id"] == v1["id"] and v2.json()["version_no"] == 2


async def test_new_proposal_supersedes_old_one(api):
    owner = await start_tx(api)
    await make_draft(api, owner)
    v1 = (await propose(api, owner)).json()
    await propose(api, owner, expected=v1["id"])
    listed = (
        await api.get(
            f"{API}/transactions/{owner['transaction_id']}/versions", headers=bearer(owner["owner_token"])
        )
    ).json()["versions"]
    assert [(v["version_no"], v["state"], v["is_current"]) for v in listed] == [
        (1, "SUPERSEDED", False),
        (2, "PROPOSED", True),
    ]


async def test_same_idempotency_key_replays_original_response(api):
    owner = await start_tx(api)
    await make_draft(api, owner)
    a = await propose(api, owner, key="retry-key-0001")
    b = await propose(api, owner, key="retry-key-0001")
    assert a.status_code == b.status_code == 201 and a.json() == b.json()
    listed = (
        await api.get(
            f"{API}/transactions/{owner['transaction_id']}/versions", headers=bearer(owner["owner_token"])
        )
    ).json()["versions"]
    assert len(listed) == 1


async def test_concurrent_duplicates_create_one_version(api):
    owner = await start_tx(api)
    await make_draft(api, owner)
    results = await asyncio.gather(*(propose(api, owner, key="double-click-01") for _ in range(4)))
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1


async def test_same_key_with_different_payload_is_409(api):
    owner = await start_tx(api)
    await make_draft(api, owner)
    await propose(api, owner, key="reused-key-001", reason="a")
    r = await propose(api, owner, key="reused-key-001", reason="b")
    assert r.status_code == 409 and r.json()["code"] == "IDEMPOTENCY_MISMATCH"


async def test_missing_idempotency_key_is_400(api):
    owner = await start_tx(api)
    await make_draft(api, owner)
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/versions",
        json={"expected_current_version_id": None},
        headers=bearer(owner["owner_token"]),
    )
    assert r.status_code == 400 and r.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"


async def test_unacknowledged_issues_block_proposal(api):
    owner = await start_tx(api)
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    cur = await make_draft(api, owner)
    draft = cur["draft"]
    draft["tax_inclusive"] = None
    r = await api.post(
        f"{API}/transactions/{tx}/draft",
        json={"draft": draft, "expected_lock_version": cur["lock_version"]},
        headers=h,
    )
    assert r.status_code == 200
    blocked = await propose(api, owner)
    assert blocked.status_code == 409 and blocked.json()["code"] == "ISSUES_UNACKNOWLEDGED"
    assert (await propose(api, owner, acknowledge_issues=True)).status_code == 201


async def test_frozen_terms_cannot_be_mutated_in_the_database(api, db):
    owner = await start_tx(api)
    await make_draft(api, owner)
    await propose(api, owner)
    with pytest.raises(DBAPIError, match="frozen"):
        await db.execute(text("UPDATE quote_versions SET canonical_json = '{}'::jsonb"))
    await db.rollback()
    await db.execute(text("UPDATE quote_versions SET state = 'SUPERSEDED'"))  # state may change
    await db.rollback()
