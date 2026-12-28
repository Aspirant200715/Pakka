from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.models import AuditEvent, Bill, Evidence, Participant, QuoteVersion, Readback, Transaction
from app.services.purge import apply_retention
from tests.conftest import bearer, make_settings, start_tx
from tests.integration.test_compare import FakeAll, reviewed_bill

API = "/api/v1"


async def test_owner_deletion_purges_personal_data_and_revokes_everyone(api, db, monkeypatch):
    owner, provider, v, bill_id = await reviewed_bill(api, monkeypatch, FakeAll())
    tx = owner["transaction_id"]
    await api.post(
        f"{API}/versions/{v['id']}/clarifications",
        json={"field": "l1", "reason": "my phone number is 98..."},
        headers=bearer(provider["session_token"]),
    )

    assert (
        await api.delete(f"{API}/transactions/{tx}", headers=bearer(provider["session_token"]))
    ).status_code == 403
    r = await api.delete(f"{API}/transactions/{tx}", headers=bearer(owner["owner_token"]))
    assert r.status_code == 200 and r.json()["state"] == "DELETED"

    for token in (owner["owner_token"], provider["session_token"]):
        assert (await api.get(f"{API}/transactions/{tx}", headers=bearer(token))).status_code == 401
        assert (await api.get(f"{API}/versions/{v['id']}", headers=bearer(token))).status_code == 401

    db.expire_all()
    t = await db.get(Transaction, tx)
    assert t.state == "DELETED" and t.deleted_at is not None and t.draft_json is None
    for ev in (await db.scalars(select(Evidence).where(Evidence.tx_id == tx))).all():
        assert ev.content is None and ev.source_text is None and ev.deleted_at is not None
    for b in (await db.scalars(select(Bill).where(Bill.tx_id == tx))).all():
        assert b.ocr_json is None and b.reviewed_json is None
    for qv in (await db.scalars(select(QuoteVersion).where(QuoteVersion.tx_id == tx))).all():
        assert qv.canonical_json == {"purged": True} and qv.annotations is None and len(qv.sha256) == 64
    assert (await db.scalars(select(Readback).where(Readback.tx_id == tx))).all() == []
    assert (await db.scalar(text("SELECT count(*) FROM idempotency"))) == 0
    assert all(
        e.meta == {} for e in (await db.scalars(select(AuditEvent).where(AuditEvent.tx_id == tx))).all()
    )
    assert all(
        p.display_name is None
        for p in (await db.scalars(select(Participant).where(Participant.transaction_id == tx))).all()
    )


async def test_live_transactions_stay_frozen_and_append_only(api, db, monkeypatch):
    owner, provider, v, _ = await reviewed_bill(api, monkeypatch, FakeAll())
    with pytest.raises(DBAPIError, match="frozen"):
        await db.execute(text("UPDATE quote_versions SET canonical_json = '{}'::jsonb"))
    await db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        await db.execute(text("UPDATE audit_events SET metadata = '{}'::jsonb"))
    await db.rollback()


async def test_api_responses_carry_security_headers(api):
    r = await api.get("/health/live")
    for h, v in {
        "x-content-type-options": "nosniff",
        "referrer-policy": "no-referrer",
        "x-frame-options": "DENY",
        "cache-control": "no-store",
    }.items():
        assert r.headers[h] == v
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


async def test_retention_drops_old_media_and_expired_transactions(api, db):
    owner = await start_tx(api)
    tx = owner["transaction_id"]
    await api.post(
        f"{API}/transactions/{tx}/evidence",
        data={"kind": "text", "text": "keyboard 1500"},
        headers=bearer(owner["owner_token"]),
    )
    await db.execute(
        update(Evidence).values(content=b"old-bytes", created_at=datetime.now(UTC) - timedelta(days=8))
    )
    await db.commit()
    stats = await apply_retention(db, make_settings())
    assert stats["media_purged"] == 1 and stats["transactions_purged"] == 0
    await db.execute(update(Transaction).values(created_at=datetime.now(UTC) - timedelta(days=31)))
    await db.commit()
    stats = await apply_retention(db, make_settings())
    assert stats["transactions_purged"] == 1
    assert (
        await api.get(f"{API}/transactions/{tx}", headers=bearer(owner["owner_token"]))
    ).status_code == 401
