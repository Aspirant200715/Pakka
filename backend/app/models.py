"""Relational model.

Integrity lives in the database, not the UI: role/enum CHECKs, non-negative money,
one active proposal per transaction (partial unique index), one approval per
(version, role), and composite foreign keys so every cross-table reference stays
inside its own transaction.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Deterministic constraint names so Alembic migrations stay reviewable.
NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

ROLES = ("customer", "provider")
TX_STATES = (
    "DRAFT",
    "PROPOSED",
    "PARTIALLY_CONFIRMED",
    "CONFIRMED",
    "BILL_REVIEW",
    "COMPARED",
    "NEEDS_CLARIFICATION",
    "RESOLVED",
    "DELETED",
    "REVOKED",
)
VERSION_STATES = ("PROPOSED", "PARTIALLY_CONFIRMED", "CONFIRMED", "SUPERSEDED")
ACTIVE_VERSION_STATES = ("PROPOSED", "PARTIALLY_CONFIRMED")
CAPABILITY_SCOPES = ("owner", "participant", "invite")
EVIDENCE_KINDS = ("audio", "text", "bill")
BILL_STATES = ("OCR_PENDING", "NEEDS_REVIEW", "REVIEWED", "FAILED")
JOB_KINDS = ("stt", "extract", "ocr", "tts", "translate")
# Teach-back: a person says a key term back in their own words before confirming.
TEACHBACK_STATES = ("OPEN", "PROCESSING", "PASSED", "RETRY", "MANUAL_REVIEWED", "UNRESOLVED", "SUPERSEDED")
TEACHBACK_RESULTS = ("PENDING", "MATCH", "CONFLICT", "APPROXIMATE", "UNKNOWN", "ERROR")
JOB_STATES = ("QUEUED", "RUNNING", "SUBMITTED", "SUCCEEDED", "FAILED", "UNKNOWN_SUBMISSION", "CANCELLED")

# Cap on evidence bytes stored in Postgres; larger media belongs in object storage.
MAX_EVIDENCE_BYTES = 8 * 1024 * 1024


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _sha256(column: str) -> str:
    return f"{column} ~ '^[0-9a-f]{{64}}$'"


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False, server_default="DRAFT")
    owner_role: Mapped[str] = mapped_column(String(16), nullable=False)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    approved_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # Mutable owner draft (extraction suggestion + edits). Frozen terms live only in quote_versions.
    draft_json: Mapped[dict | None] = mapped_column(JSONB)
    lock_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Per transaction: the customer must say the agreed total back before confirming.
    teachback: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    __table_args__ = (
        CheckConstraint(_in("state", TX_STATES), name="state"),
        CheckConstraint(_in("owner_role", ROLES), name="owner_role"),
        CheckConstraint("lock_version >= 0", name="lock_version"),
        # Pointers must reference versions of this same transaction (composite FKs).
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_transactions_current_version",
            use_alter=True,
        ),
        ForeignKeyConstraint(
            ["id", "approved_version_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_transactions_approved_version",
            use_alter=True,
        ),
    )


class Participant(Base):
    __tablename__ = "participants"

    id: Mapped[uuid.UUID] = _uuid_pk()
    transaction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    preferred_lang: Mapped[str] = mapped_column(String(8), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        UniqueConstraint("transaction_id", "role"),
        # Targets for composite FKs from approvals/evidence.
        UniqueConstraint("transaction_id", "id"),
        UniqueConstraint("transaction_id", "id", "role"),
        CheckConstraint(_in("role", ROLES), name="role"),
        CheckConstraint("preferred_lang ~ '^[a-z]{2}-IN$'", name="preferred_lang"),
    )


class Capability(Base):
    __tablename__ = "capabilities"

    id: Mapped[uuid.UUID] = _uuid_pk()
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("participants.id"), nullable=False, index=True
    )
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # single-use invites
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        CheckConstraint(_in("scope", CAPABILITY_SCOPES), name="scope"),
        CheckConstraint(_sha256("token_hash"), name="token_hash_sha256"),
    )


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), nullable=False, index=True)
    participant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    mime: Mapped[str] = mapped_column(String(100), nullable=False)
    language: Mapped[str | None] = mapped_column(String(8))
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content: Mapped[bytes | None] = mapped_column("bytes", LargeBinary, nullable=True)
    source_text: Mapped[str | None] = mapped_column(Text)
    consent_ref: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = _created_at()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("tx_id", "id"),
        CheckConstraint(_in("kind", EVIDENCE_KINDS), name="kind"),
        CheckConstraint(_sha256("sha256"), name="sha256"),
        CheckConstraint("byte_size >= 0", name="byte_size"),
        CheckConstraint(f"bytes IS NULL OR octet_length(bytes) <= {MAX_EVIDENCE_BYTES}", name="bytes_cap"),
        # Recorded audio and bill photos are only processed with an explicit consent reference.
        CheckConstraint("kind = 'text' OR consent_ref IS NOT NULL", name="media_consent"),
        ForeignKeyConstraint(
            ["tx_id", "participant_id"],
            ["participants.transaction_id", "participants.id"],
            name="fk_evidence_participant",
        ),
    )


class QuoteVersion(Base):
    __tablename__ = "quote_versions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    canonical_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # Evidence, provenance and review notes behind the terms; not part of the hashed agreement.
    annotations: Mapped[dict | None] = mapped_column(JSONB)
    serializer_version: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500))
    state: Mapped[str] = mapped_column(String(32), nullable=False, server_default="PROPOSED")
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        UniqueConstraint("tx_id", "version_no"),
        UniqueConstraint("tx_id", "id"),
        CheckConstraint("version_no > 0", name="version_no"),
        CheckConstraint("serializer_version > 0", name="serializer_version"),
        CheckConstraint(_in("state", VERSION_STATES), name="state"),
        CheckConstraint(_sha256("sha256"), name="sha256"),
        ForeignKeyConstraint(
            ["tx_id", "parent_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_quote_versions_parent",
        ),
        ForeignKeyConstraint(
            ["tx_id", "created_by"],
            ["participants.transaction_id", "participants.id"],
            name="fk_quote_versions_created_by",
        ),
        # Exactly one current proposal per transaction, enforced by the database.
        Index(
            "uq_quote_versions_one_active",
            "tx_id",
            unique=True,
            postgresql_where=text(_in("state", ACTIVE_VERSION_STATES)),
        ),
    )


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    shown_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    consent_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    confirmed_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        UniqueConstraint("version_id", "role"),
        CheckConstraint(_in("role", ROLES), name="role"),
        CheckConstraint(_sha256("digest"), name="digest"),
        CheckConstraint(_sha256("shown_content_hash"), name="shown_content_hash"),
        ForeignKeyConstraint(
            ["tx_id", "version_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_approvals_version",
        ),
        # The approving participant must belong to the same transaction and hold this role.
        ForeignKeyConstraint(
            ["tx_id", "participant_id", "role"],
            ["participants.transaction_id", "participants.id", "participants.role"],
            name="fk_approvals_participant",
        ),
    )


class Bill(Base):
    __tablename__ = "bills"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), nullable=False, index=True)
    evidence_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    approved_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)  # bill upload sequence per tx
    state: Mapped[str] = mapped_column(String(16), nullable=False, server_default="OCR_PENDING")
    ocr_json: Mapped[dict | None] = mapped_column(JSONB)  # untrusted candidate from Document AI
    reviewed_json: Mapped[dict | None] = mapped_column(JSONB)  # human-reviewed lines with provenance
    total_paise: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        UniqueConstraint("tx_id", "version_no"),
        UniqueConstraint("tx_id", "id"),
        CheckConstraint("version_no > 0", name="version_no"),
        CheckConstraint(_in("state", BILL_STATES), name="state"),
        CheckConstraint("total_paise IS NULL OR total_paise >= 0", name="total_paise"),
        ForeignKeyConstraint(
            ["tx_id", "evidence_id"], ["evidence.tx_id", "evidence.id"], name="fk_bills_evidence"
        ),
        ForeignKeyConstraint(
            ["tx_id", "approved_version_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_bills_approved_version",
        ),
    )


class Comparison(Base):
    __tablename__ = "comparisons"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), nullable=False, index=True)
    approved_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    bill_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    results: Mapped[dict] = mapped_column(JSONB, nullable=False)
    approved_total_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    billed_total_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    delta_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)  # billed - approved; may be negative
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        UniqueConstraint("approved_version_id", "bill_id", "input_hash"),
        CheckConstraint("approved_total_paise >= 0", name="approved_total_paise"),
        CheckConstraint("billed_total_paise >= 0", name="billed_total_paise"),
        CheckConstraint("delta_paise = billed_total_paise - approved_total_paise", name="delta"),
        CheckConstraint(_sha256("input_hash"), name="input_hash"),
        ForeignKeyConstraint(
            ["tx_id", "approved_version_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_comparisons_approved_version",
        ),
        ForeignKeyConstraint(["tx_id", "bill_id"], ["bills.tx_id", "bills.id"], name="fk_comparisons_bill"),
    )


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False, server_default="QUEUED")
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    provider_job_id: Mapped[str | None] = mapped_column(String(200))
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    lease_owner: Mapped[str | None] = mapped_column(String(64))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("tx_id", "kind", "input_hash"),
        CheckConstraint(_in("kind", JOB_KINDS), name="kind"),
        CheckConstraint(_in("state", JOB_STATES), name="state"),
        CheckConstraint("attempts >= 0", name="attempts"),
        CheckConstraint(_sha256("input_hash"), name="input_hash"),
        ForeignKeyConstraint(
            ["tx_id", "evidence_id"], ["evidence.tx_id", "evidence.id"], name="fk_jobs_evidence"
        ),
        Index("ix_jobs_state_next_poll_at", "state", "next_poll_at"),
    )


class IdempotencyKey(Base):
    __tablename__ = "idempotency"

    id: Mapped[uuid.UUID] = _uuid_pk()
    actor_id: Mapped[str] = mapped_column(String(80), nullable=False)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    path: Mapped[str] = mapped_column(String(300), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int | None] = mapped_column(Integer)
    response_body: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("actor_id", "key"),
        CheckConstraint(_sha256("request_hash"), name="request_hash"),
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tx_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), nullable=False, index=True)
    actor_participant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    role: Mapped[str | None] = mapped_column(String(16))
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # Set for state transitions that must happen exactly once (e.g. "confirmed:<version_id>").
    event_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    meta: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        CheckConstraint(f"role IS NULL OR {_in('role', ROLES)}", name="role"),
        ForeignKeyConstraint(
            ["tx_id", "actor_participant_id"],
            ["participants.transaction_id", "participants.id"],
            name="fk_audit_events_actor",
        ),
    )


class RateLimit(Base):
    __tablename__ = "rate_limits"

    bucket: Mapped[str] = mapped_column(String(200), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (CheckConstraint("count > 0", name="count"),)


class Readback(Base):
    """Cached display artifact: what a participant was shown and heard for a frozen version."""

    __tablename__ = "readbacks"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    lang: Mapped[str] = mapped_column(String(8), nullable=False)
    labels: Mapped[dict] = mapped_column(JSONB, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    audio: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        UniqueConstraint("version_id", "lang"),
        CheckConstraint(_sha256("sha256"), name="sha256"),
        CheckConstraint("lang ~ '^[a-z]{2}-IN$'", name="lang"),
        ForeignKeyConstraint(
            ["tx_id", "version_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_readbacks_version",
        ),
    )


class TeachbackChallenge(Base):
    """One question for one person about one term of one frozen version. The expected answer stays here."""

    __tablename__ = "teachback_challenges"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("participants.id"), nullable=False)
    field_path: Mapped[str] = mapped_column(String(40), nullable=False)
    expected_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_lang: Mapped[str] = mapped_column(String(8), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="OPEN")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("version_id", "participant_id", "field_path"),
        CheckConstraint(_in("status", TEACHBACK_STATES), name="status"),
        CheckConstraint(_sha256("expected_digest"), name="expected_digest"),
        CheckConstraint("prompt_lang ~ '^[a-z]{2}-IN$'", name="prompt_lang"),
        CheckConstraint("attempts >= 0", name="attempts"),
        ForeignKeyConstraint(
            ["tx_id", "version_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_teachback_challenges_version",
        ),
    )


class TeachbackAttempt(Base):
    __tablename__ = "teachback_attempts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    challenge_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teachback_challenges.id"), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    answer_source: Mapped[str] = mapped_column(String(8), nullable=False)
    answer_text: Mapped[str | None] = mapped_column(Text)
    normalized: Mapped[dict | None] = mapped_column(JSONB)
    match_result: Mapped[str] = mapped_column(String(16), nullable=False, server_default="PENDING")
    model: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        UniqueConstraint("challenge_id", "attempt_no"),
        CheckConstraint(_in("answer_source", ("voice", "typed")), name="answer_source"),
        CheckConstraint(_in("match_result", TEACHBACK_RESULTS), name="match_result"),
        CheckConstraint("attempt_no > 0", name="attempt_no"),
    )


class Receipt(Base):
    """A signed statement of what was confirmed. The payload carries no names or amounts."""

    __tablename__ = "receipts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tx_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), nullable=False, index=True)
    version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    signature: Mapped[str] = mapped_column(String(64), nullable=False)
    key_id: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(_in("kind", ("quote_confirmed", "bill_matched")), name="kind"),
        CheckConstraint(_sha256("content_sha256"), name="content_sha256"),
        CheckConstraint(_sha256("signature"), name="signature"),
        ForeignKeyConstraint(
            ["tx_id", "version_id"],
            ["quote_versions.tx_id", "quote_versions.id"],
            name="fk_receipts_version",
        ),
    )
