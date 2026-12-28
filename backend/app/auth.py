"""Capability auth (blueprint p.10, p.14).

Every secret is 256 random bits, shown once, stored only as SHA-256. A bearer token resolves to
one participant of one transaction with one scope; the transaction id in a URL is never
authorization, and a role is never read from request JSON.

Scopes:
- owner:       the person who started the transaction (can edit drafts, create invites)
- participant: the invited counterparty, after exchanging an invite
- invite:      single-use link secret; only accepted by POST /invites/exchange, never as a bearer
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import ApiError
from app.models import Capability, Participant, Transaction

OWNER_TTL = timedelta(days=7)
INVITE_TTL = timedelta(hours=24)
SESSION_TTL = timedelta(hours=24)


def new_token() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Actor:
    capability_id: uuid.UUID
    participant_id: uuid.UUID
    tx_id: uuid.UUID
    role: str
    scope: str  # owner | participant

    @property
    def is_owner(self) -> bool:
        return self.scope == "owner"

    @property
    def actor_key(self) -> str:
        return f"cap:{self.capability_id}"


def _unauthenticated() -> ApiError:
    return ApiError(401, "UNAUTHENTICATED", "This link or session is missing, expired or revoked.")


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthenticated()
    return token.strip()


async def authenticate(token: str, db: AsyncSession) -> Actor:
    row = (
        await db.execute(
            select(Capability, Participant, Transaction)
            .join(Participant, Participant.id == Capability.participant_id)
            .join(Transaction, Transaction.id == Participant.transaction_id)
            .where(Capability.token_hash == hash_token(token))
        )
    ).one_or_none()
    if row is None:
        raise _unauthenticated()
    cap, participant, tx = row
    if (
        cap.scope == "invite"
        or cap.revoked_at is not None
        or cap.expires_at <= now()
        or tx.deleted_at is not None
    ):
        raise _unauthenticated()
    return Actor(cap.id, participant.id, tx.id, participant.role, cap.scope)


async def current_actor(request: Request, db: AsyncSession = Depends(get_session)) -> Actor:
    return await authenticate(_bearer(request), db)


async def tx_actor(tx_id: uuid.UUID, actor: Actor = Depends(current_actor)) -> Actor:
    """Actor for /transactions/{tx_id}/...; another transaction's id looks like it does not exist."""
    if actor.tx_id != tx_id:
        raise ApiError(404, "NOT_FOUND", "Transaction not found.")
    return actor


async def tx_owner(actor: Actor = Depends(tx_actor)) -> Actor:
    if not actor.is_owner:
        raise ApiError(403, "FORBIDDEN", "Only the person who started this transaction can do that.")
    return actor
