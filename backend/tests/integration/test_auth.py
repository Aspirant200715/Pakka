import asyncio
import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.models import Capability
from tests.conftest import CONSENT, bearer, join, start_tx

API = "/api/v1"


async def test_owner_can_read_own_transaction(api):
    owner = await start_tx(api)
    r = await api.get(f"{API}/transactions/{owner['transaction_id']}", headers=bearer(owner["owner_token"]))
    assert r.status_code == 200
    body = r.json()
    assert body["me"] == {"role": "customer", "scope": "owner", "preferred_lang": "bn-IN"}
    assert body["state"] == "DRAFT"
    assert [p["role"] for p in body["participants"]] == ["customer"]


async def test_consent_must_be_explicitly_true(api):
    for consent in ({"accepted": False, "version": "v1"}, {"version": "v1"}, None):
        body = {"owner_role": "customer", "owner_lang": "hi-IN"}
        if consent is not None:
            body["consent"] = consent
        r = await api.post(f"{API}/transactions", json=body)
        assert r.status_code == 422, r.text


async def test_unsupported_language_is_rejected(api):
    r = await api.post(
        f"{API}/transactions", json={"owner_role": "customer", "owner_lang": "ta-IN", "consent": CONSENT}
    )
    assert r.status_code == 422
    assert r.json()["code"] == "LANGUAGE_UNSUPPORTED"


async def test_missing_or_garbage_token_is_401(api):
    owner = await start_tx(api)
    tx = owner["transaction_id"]
    assert (await api.get(f"{API}/transactions/{tx}")).status_code == 401
    assert (await api.get(f"{API}/transactions/{tx}", headers=bearer("x" * 43))).status_code == 401
    assert (
        await api.get(f"{API}/transactions/{tx}", headers={"Authorization": "Basic abc"})
    ).status_code == 401


async def test_guessed_or_foreign_transaction_id_is_404(api):
    a = await start_tx(api)
    b = await start_tx(api)
    for tx in (str(uuid.uuid4()), b["transaction_id"]):
        r = await api.get(f"{API}/transactions/{tx}", headers=bearer(a["owner_token"]))
        assert r.status_code == 404


async def test_invite_exchange_gives_role_scoped_session(api):
    owner = await start_tx(api)
    tx = owner["transaction_id"]
    provider = await join(api, owner)
    assert provider["role"] == "provider" and provider["transaction_id"] == tx
    r = await api.get(f"{API}/transactions/{tx}", headers=bearer(provider["session_token"]))
    assert r.status_code == 200
    body = r.json()
    assert body["me"] == {"role": "provider", "scope": "participant", "preferred_lang": "kn-IN"}
    assert body["draft"] is None
    assert {p["role"]: p["joined"] for p in body["participants"]} == {"customer": True, "provider": True}


async def test_participant_cannot_create_invites(api):
    owner = await start_tx(api)
    provider = await join(api, owner)
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/invites",
        json={"role": "customer"},
        headers=bearer(provider["session_token"]),
    )
    assert r.status_code == 403


async def test_cannot_invite_own_role(api):
    owner = await start_tx(api)
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/invites",
        json={"role": "customer"},
        headers=bearer(owner["owner_token"]),
    )
    assert r.status_code == 422


async def _invite(api, owner):
    r = await api.post(
        f"{API}/transactions/{owner['transaction_id']}/invites",
        json={"role": "provider"},
        headers=bearer(owner["owner_token"]),
    )
    return r.json()["invite_token"]


async def test_invite_is_single_use(api):
    owner = await start_tx(api)
    token = await _invite(api, owner)
    assert (await api.post(f"{API}/invites/exchange", json={"token": token})).status_code == 200
    r = await api.post(f"{API}/invites/exchange", json={"token": token})
    assert r.status_code == 401 and r.json()["code"] == "INVITE_INVALID"


async def test_concurrent_exchange_of_one_invite_succeeds_once(api):
    owner = await start_tx(api)
    token = await _invite(api, owner)
    results = await asyncio.gather(
        *(api.post(f"{API}/invites/exchange", json={"token": token}) for _ in range(5))
    )
    assert sorted(r.status_code for r in results) == [200, 401, 401, 401, 401]


async def test_expired_invite_is_rejected(api, db):
    owner = await start_tx(api)
    token = await _invite(api, owner)
    await db.execute(
        update(Capability)
        .where(Capability.token_hash == hashlib.sha256(token.encode()).hexdigest())
        .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await db.commit()
    assert (await api.post(f"{API}/invites/exchange", json={"token": token})).status_code == 401


async def test_rotating_an_invite_revokes_the_old_link(api):
    owner = await start_tx(api)
    old = await _invite(api, owner)
    new = await _invite(api, owner)
    assert (await api.post(f"{API}/invites/exchange", json={"token": old})).status_code == 401
    assert (await api.post(f"{API}/invites/exchange", json={"token": new})).status_code == 200


async def test_invite_secret_is_not_a_bearer_token(api):
    owner = await start_tx(api)
    token = await _invite(api, owner)
    r = await api.get(f"{API}/transactions/{owner['transaction_id']}", headers=bearer(token))
    assert r.status_code == 401


async def test_revoked_capability_is_rejected(api, db):
    owner = await start_tx(api)
    await db.execute(update(Capability).values(revoked_at=datetime.now(UTC)))
    await db.commit()
    r = await api.get(f"{API}/transactions/{owner['transaction_id']}", headers=bearer(owner["owner_token"]))
    assert r.status_code == 401


async def test_only_token_hashes_are_stored(api, db):
    owner = await start_tx(api)
    hashes = (await db.scalars(select(Capability.token_hash))).all()
    assert hashes == [hashlib.sha256(owner["owner_token"].encode()).hexdigest()]


async def test_participant_can_change_own_language(api):
    owner = await start_tx(api)
    tx = owner["transaction_id"]
    r = await api.post(
        f"{API}/transactions/{tx}/participants/me",
        json={"preferred_lang": "hi-IN"},
        headers=bearer(owner["owner_token"]),
    )
    assert r.status_code == 200 and r.json()["preferred_lang"] == "hi-IN"


async def test_transaction_creation_is_rate_limited(api):
    body = {"owner_role": "customer", "owner_lang": "en-IN", "consent": CONSENT}
    statuses = [(await api.post(f"{API}/transactions", json=body)).status_code for _ in range(31)]
    assert statuses[:30] == [201] * 30
    last = await api.post(f"{API}/transactions", json=body)
    assert last.status_code == 429 and int(last.headers["retry-after"]) >= 1
    assert last.json()["retryable"] is True


async def test_expired_session_is_not_shown_as_joined(api, db):
    owner = await start_tx(api)
    provider = await join(api, owner)
    await db.execute(
        update(Capability)
        .where(Capability.token_hash == hashlib.sha256(provider["session_token"].encode()).hexdigest())
        .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await db.commit()
    r = await api.get(f"{API}/transactions/{owner['transaction_id']}", headers=bearer(owner["owner_token"]))
    assert {p["role"]: p["joined"] for p in r.json()["participants"]} == {"customer": True, "provider": False}
