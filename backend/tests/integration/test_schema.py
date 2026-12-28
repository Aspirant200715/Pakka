"""Database-level trust invariants (blueprint p.6, p.8). These must hold even if the API has a bug."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import (
    Approval,
    AuditEvent,
    Bill,
    Capability,
    Comparison,
    Evidence,
    Participant,
    QuoteVersion,
    Transaction,
)


def h(s: str = "x") -> str:
    return hashlib.sha256(s.encode()).hexdigest()


async def make_tx(db, owner_role="customer"):
    tx = Transaction(owner_role=owner_role)
    db.add(tx)
    await db.flush()
    cust = Participant(transaction_id=tx.id, role="customer", preferred_lang="bn-IN")
    prov = Participant(transaction_id=tx.id, role="provider", preferred_lang="kn-IN")
    db.add_all([cust, prov])
    await db.flush()
    return tx, cust, prov


async def make_version(db, tx, author, no=1, state="PROPOSED", parent_id=None):
    v = QuoteVersion(
        tx_id=tx.id,
        version_no=no,
        parent_id=parent_id,
        canonical_json={"schema_version": 1},
        serializer_version=1,
        sha256=h(f"v{no}"),
        state=state,
        created_by=author.id,
    )
    db.add(v)
    await db.flush()
    return v


def approval(tx, version, participant, role=None):
    return Approval(
        tx_id=tx.id,
        version_id=version.id,
        participant_id=participant.id,
        role=role or participant.role,
        digest=version.sha256,
        shown_content_hash=h("shown"),
        consent_ref="consent:v1",
    )


async def assert_rejected(db, *objs, exc=IntegrityError):
    db.add_all(objs)
    with pytest.raises(exc):
        await db.flush()
    await db.rollback()


async def test_valid_graph_commits(db):
    tx, cust, prov = await make_tx(db)
    v = await make_version(db, tx, cust)
    db.add_all([approval(tx, v, cust), approval(tx, v, prov)])
    tx.current_version_id = v.id
    tx.approved_version_id = v.id
    await db.commit()


async def test_second_active_proposal_is_rejected(db):
    tx, cust, _ = await make_tx(db)
    await make_version(db, tx, cust, no=1)
    await db.commit()
    await assert_rejected(
        db,
        QuoteVersion(
            tx_id=tx.id,
            version_no=2,
            canonical_json={},
            serializer_version=1,
            sha256=h("v2"),
            state="PARTIALLY_CONFIRMED",
            created_by=cust.id,
        ),
    )


async def test_new_proposal_allowed_after_superseding_old_one(db):
    tx, cust, _ = await make_tx(db)
    v1 = await make_version(db, tx, cust, no=1)
    v1.state = "SUPERSEDED"
    await db.flush()
    await make_version(db, tx, cust, no=2, parent_id=v1.id)
    await db.commit()


async def test_duplicate_version_number_is_rejected(db):
    tx, cust, _ = await make_tx(db)
    await make_version(db, tx, cust, no=1, state="SUPERSEDED")
    await db.commit()
    with pytest.raises(IntegrityError):
        await make_version(db, tx, cust, no=1, state="CONFIRMED")
    await db.rollback()


async def test_second_approval_for_same_version_and_role_is_rejected(db):
    tx, cust, _ = await make_tx(db)
    v = await make_version(db, tx, cust)
    db.add(approval(tx, v, cust))
    await db.commit()
    await assert_rejected(db, approval(tx, v, cust))


async def test_approval_role_must_match_participant_role(db):
    tx, cust, _ = await make_tx(db)
    v = await make_version(db, tx, cust)
    await db.commit()
    await assert_rejected(db, approval(tx, v, cust, role="provider"))


async def test_approval_by_participant_of_another_transaction_is_rejected(db):
    tx, cust, _ = await make_tx(db)
    _, other_cust, _ = await make_tx(db)
    v = await make_version(db, tx, cust)
    await db.commit()
    await assert_rejected(db, approval(tx, v, other_cust))


async def test_cross_transaction_version_pointer_is_rejected(db):
    tx_a, _, _ = await make_tx(db)
    tx_b, cust_b, _ = await make_tx(db)
    v_b = await make_version(db, tx_b, cust_b)
    await db.commit()
    tx_a.current_version_id = v_b.id
    with pytest.raises(IntegrityError):
        await db.flush()
    await db.rollback()


async def test_cross_transaction_parent_version_is_rejected(db):
    tx_a, cust_a, _ = await make_tx(db)
    tx_b, cust_b, _ = await make_tx(db)
    v_b = await make_version(db, tx_b, cust_b, state="SUPERSEDED")
    await db.commit()
    with pytest.raises(IntegrityError):
        await make_version(db, tx_a, cust_a, parent_id=v_b.id)
    await db.rollback()


async def test_negative_bill_total_is_rejected(db):
    tx, cust, _ = await make_tx(db)
    v = await make_version(db, tx, cust, state="CONFIRMED")
    ev = Evidence(tx_id=tx.id, kind="bill", mime="image/jpeg", sha256=h(), byte_size=10, consent_ref="c")
    db.add(ev)
    await db.commit()
    await assert_rejected(
        db,
        Bill(tx_id=tx.id, evidence_id=ev.id, approved_version_id=v.id, version_no=1, total_paise=-1),
    )


async def test_comparison_delta_must_equal_billed_minus_approved(db):
    tx, cust, _ = await make_tx(db)
    v = await make_version(db, tx, cust, state="CONFIRMED")
    ev = Evidence(tx_id=tx.id, kind="bill", mime="image/jpeg", sha256=h(), byte_size=10, consent_ref="c")
    db.add(ev)
    await db.flush()
    bill = Bill(tx_id=tx.id, evidence_id=ev.id, approved_version_id=v.id, version_no=1, total_paise=220000)
    db.add(bill)
    await db.commit()

    # Rollback expires ORM objects; keep plain ids for the second attempt.
    tx_id, v_id, bill_id = tx.id, v.id, bill.id

    def cmp(delta):
        return Comparison(
            tx_id=tx_id,
            approved_version_id=v_id,
            bill_id=bill_id,
            results={},
            approved_total_paise=180000,
            billed_total_paise=220000,
            delta_paise=delta,
            input_hash=h(str(delta)),
        )

    await assert_rejected(db, cmp(0))
    db.add(cmp(40000))
    await db.commit()


async def test_media_evidence_requires_consent_but_typed_text_does_not(db):
    tx, _, _ = await make_tx(db)
    await db.commit()
    tx_id = tx.id
    await assert_rejected(db, Evidence(tx_id=tx_id, kind="audio", mime="audio/webm", sha256=h(), byte_size=1))
    db.add(Evidence(tx_id=tx_id, kind="text", mime="text/plain", sha256=h(), byte_size=1, source_text="1500"))
    await db.commit()


@pytest.mark.parametrize(
    "participant",
    [
        {"role": "admin", "preferred_lang": "hi-IN"},
        {"role": "customer", "preferred_lang": "hindi"},
    ],
)
async def test_participant_enums_are_checked(db, participant):
    tx = Transaction(owner_role="customer")
    db.add(tx)
    await db.commit()
    await assert_rejected(db, Participant(transaction_id=tx.id, **participant))


async def test_one_participant_per_role(db):
    tx, _, _ = await make_tx(db)
    await db.commit()
    await assert_rejected(db, Participant(transaction_id=tx.id, role="customer", preferred_lang="hi-IN"))


async def test_capability_stores_only_a_sha256_hash(db):
    _, cust, _ = await make_tx(db)
    await db.commit()
    expires = datetime.now(UTC) + timedelta(hours=24)
    await assert_rejected(
        db,
        Capability(token_hash="raw-token-value", participant_id=cust.id, scope="owner", expires_at=expires),
    )


async def test_audit_events_are_append_only(db):
    tx, _, _ = await make_tx(db)
    db.add(AuditEvent(tx_id=tx.id, event_type="created"))
    await db.commit()
    for sql in ("UPDATE audit_events SET event_type = 'x'", "DELETE FROM audit_events"):
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(text(sql))
        await db.rollback()


async def test_transition_event_key_is_unique(db):
    tx, _, _ = await make_tx(db)
    key = f"confirmed:{uuid.uuid4()}"
    db.add(AuditEvent(tx_id=tx.id, event_type="confirmed", event_key=key))
    await db.commit()
    await assert_rejected(db, AuditEvent(tx_id=tx.id, event_type="confirmed", event_key=key))


async def test_evidence_uploader_must_belong_to_same_transaction(db):
    tx, _, _ = await make_tx(db)
    _, other_cust, _ = await make_tx(db)
    await db.commit()
    await assert_rejected(
        db,
        Evidence(
            tx_id=tx.id, participant_id=other_cust.id, kind="text", mime="text/plain", sha256=h(), byte_size=1
        ),
    )


async def test_version_author_must_belong_to_same_transaction(db):
    tx, _, _ = await make_tx(db)
    _, other_cust, _ = await make_tx(db)
    await db.commit()
    with pytest.raises(IntegrityError):
        await make_version(db, tx, other_cust)
    await db.rollback()


async def test_audit_actor_must_belong_to_same_transaction(db):
    tx, _, _ = await make_tx(db)
    _, other_cust, _ = await make_tx(db)
    await db.commit()
    await assert_rejected(db, AuditEvent(tx_id=tx.id, actor_participant_id=other_cust.id, event_type="x"))
