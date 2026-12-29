from tests.conftest import approve, bearer, confirmed_quote, propose, start_tx
from tests.integration.test_compare import FakeAll, reviewed_bill

API = "/api/v1"


async def verify(api, token, tx, version_id=None):
    q = f"?version_id={version_id}" if version_id else ""
    r = await api.get(f"{API}/transactions/{tx}/verification{q}", headers=bearer(token))
    assert r.status_code == 200, r.text
    body = r.json()
    return body, {c["id"]: c["status"] for c in body["checkpoints"]}


async def test_new_transaction_has_nothing_complete(api):
    owner = await start_tx(api)
    body, s = await verify(api, owner["owner_token"], owner["transaction_id"])
    assert body["complete_count"] == 0 and s["quote_captured"] == "NOT_AVAILABLE"
    assert body["overall_status"] == "READY_FOR_REVIEW"


async def test_one_confirmation_is_not_both(api):
    from tests.conftest import NoopVoice, join, make_draft

    api._transport.app.state.sarvam = NoopVoice()
    owner = await start_tx(api)
    await join(api, owner)
    await make_draft(api, owner)
    v = (await propose(api, owner)).json()
    await approve(api, owner["owner_token"], v)
    _, s = await verify(api, owner["owner_token"], owner["transaction_id"])
    assert s["quote_captured"] == "COMPLETE" and s["both_confirmed"] == "PENDING"


async def test_full_loop_bill_difference_revision_and_resolution(api, monkeypatch):
    owner, provider, v1, bill_id = await reviewed_bill(api, monkeypatch, FakeAll())
    tx, ot, pt = owner["transaction_id"], owner["owner_token"], provider["session_token"]

    body, s = await verify(api, pt, tx)
    assert [s[k] for k in ("quote_captured", "terms_evidenced", "both_confirmed")] == ["COMPLETE"] * 3
    assert s["bill_compared"] == "PENDING" and body["overall_status"] == "QUOTE_CONFIRMED"

    cmp1 = (await api.post(f"{API}/bills/{bill_id}/compare", json={}, headers=bearer(pt))).json()
    body, s = await verify(api, pt, tx)
    assert s["bill_compared"] == "COMPLETE" and s["discrepancies_resolved"] == "NEEDS_REVIEW"
    assert body["overall_status"] == "NEEDS_CLARIFICATION" and body["complete_count"] == 4

    # Only the owner drafts a revision; it adds the extra line and nothing is approved yet.
    assert (await api.post(f"{API}/comparisons/{cmp1['id']}/revise", headers=bearer(pt))).status_code == 403
    rev = (await api.post(f"{API}/comparisons/{cmp1['id']}/revise", headers=bearer(ot))).json()
    assert [i["label"] for i in rev["draft"]["items"]][-1] == "Cleaning"
    # Lines that did not change keep the words they came from; the new line is marked as from the bill.
    first, last = rev["draft"]["items"][0], rev["draft"]["items"][-1]
    assert first["evidence"] and first["provenance"]["source"] == "human"  # as it was in version 1
    assert last["provenance"]["source"] == "bill" and not last["evidence"]
    assert rev["draft"]["computed_total_paise"] == 220000

    v2 = await propose(
        api, owner, expected=v1["id"], reason="Cleaning added after inspection", acknowledge_issues=True
    )
    assert v2.status_code == 201, v2.text
    v2 = v2.json()
    body, s = await verify(api, pt, tx)
    assert s["both_confirmed"] == "PENDING"  # the earlier version stays agreed until this one is confirmed
    assert body["approved_version_id"] == v1["id"]

    assert (await approve(api, ot, v2)).status_code == 200
    assert (await approve(api, pt, v2)).json()["version_state"] == "CONFIRMED"

    cmp2 = await api.post(
        f"{API}/bills/{bill_id}/compare", json={"approved_version_id": v2["id"]}, headers=bearer(pt)
    )
    assert cmp2.status_code == 200 and cmp2.json()["resolved"] is True
    body, s = await verify(api, pt, tx)
    assert body["complete_count"] == 5 and body["overall_status"] == "RESOLVED"

    # Looking back at version 1, its comparison is no longer the current one.
    _, s1 = await verify(api, pt, tx, v1["id"])
    assert s1["bill_compared"] == "STALE"


async def test_verification_is_role_scoped(api):
    owner, _, _ = await confirmed_quote(api)
    other = await start_tx(api)
    r = await api.get(
        f"{API}/transactions/{owner['transaction_id']}/verification", headers=bearer(other["owner_token"])
    )
    assert r.status_code == 404
