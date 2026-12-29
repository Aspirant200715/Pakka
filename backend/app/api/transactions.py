import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.auth import (
    INVITE_TTL,
    OWNER_TTL,
    SESSION_TTL,
    Actor,
    hash_token,
    new_token,
    now,
    tx_actor,
    tx_owner,
)
from app.db import get_session
from app.errors import ApiError
from app.models import AuditEvent, Capability, Participant, Transaction
from app.realtime import notify
from app.schemas import (
    CreateInviteIn,
    CreateTransactionIn,
    CreateTransactionOut,
    ExchangeIn,
    ExchangeOut,
    InviteOut,
    MeView,
    ParticipantView,
    TransactionView,
    UpdateMeIn,
)
from app.services.purge import purge_transaction

router = APIRouter(tags=["transactions"])


def _check_lang(request: Request, lang: str | None) -> None:
    if lang is not None and lang not in request.app.state.settings.languages:
        raise ApiError(422, "LANGUAGE_UNSUPPORTED", f"Language {lang} is not supported yet.")


@router.post("/transactions", status_code=201, response_model=CreateTransactionOut)
async def create_transaction(
    body: CreateTransactionIn, request: Request, db: AsyncSession = Depends(get_session)
) -> CreateTransactionOut:
    _check_lang(request, body.owner_lang)
    await ratelimit.enforce(db, f"tx-create:{ratelimit.client_ip(request)}", limit=30, window_s=3600)

    tx = Transaction(owner_role=body.owner_role, teachback=body.teachback)
    db.add(tx)
    await db.flush()
    owner = Participant(
        transaction_id=tx.id,
        role=body.owner_role,
        preferred_lang=body.owner_lang,
        display_name=body.display_name,
    )
    db.add(owner)
    await db.flush()
    token = new_token()
    expires = now() + OWNER_TTL
    db.add(
        Capability(token_hash=hash_token(token), participant_id=owner.id, scope="owner", expires_at=expires)
    )
    db.add(
        AuditEvent(
            tx_id=tx.id,
            actor_participant_id=owner.id,
            role=owner.role,
            event_type="transaction_created",
            meta={
                "consent_version": body.consent.version,
                "lang": body.owner_lang,
                "teachback": body.teachback,
            },
        )
    )
    await db.commit()
    return CreateTransactionOut(transaction_id=tx.id, role=owner.role, owner_token=token, expires_at=expires)


@router.get("/transactions/{tx_id}", response_model=TransactionView)
async def get_transaction(
    tx_id: uuid.UUID, actor: Actor = Depends(tx_actor), db: AsyncSession = Depends(get_session)
) -> TransactionView:
    tx = await db.get(Transaction, tx_id)
    participants = (await db.scalars(select(Participant).where(Participant.transaction_id == tx_id))).all()
    active = set(
        (
            await db.scalars(
                select(Capability.participant_id).where(
                    Capability.participant_id.in_([p.id for p in participants]),
                    Capability.scope.in_(("owner", "participant")),
                    Capability.revoked_at.is_(None),
                    Capability.expires_at > now(),
                )
            )
        ).all()
    )
    me = next(p for p in participants if p.id == actor.participant_id)
    return TransactionView(
        id=tx.id,
        state=tx.state,
        created_at=tx.created_at,
        me=MeView(role=me.role, scope=actor.scope, preferred_lang=me.preferred_lang),
        participants=[
            ParticipantView(
                role=p.role,
                preferred_lang=p.preferred_lang,
                display_name=p.display_name,
                joined=p.id in active,
            )
            for p in sorted(participants, key=lambda p: p.role)
        ],
        current_version_id=tx.current_version_id,
        approved_version_id=tx.approved_version_id,
        teachback=tx.teachback,
        draft=tx.draft_json if actor.is_owner else None,
    )


@router.post("/transactions/{tx_id}/participants/me", response_model=MeView)
async def update_me(
    body: UpdateMeIn,
    request: Request,
    actor: Actor = Depends(tx_actor),
    db: AsyncSession = Depends(get_session),
) -> MeView:
    _check_lang(request, body.preferred_lang)
    me = await db.get(Participant, actor.participant_id)
    # Screens report the language on every load; only a real change is written and pushed live
    # (the other person's screen shows each side's language).
    if me.preferred_lang != body.preferred_lang:
        me.preferred_lang = body.preferred_lang
        await notify(db, actor.tx_id, "participant_updated", role=me.role)
        await db.commit()
    return MeView(role=me.role, scope=actor.scope, preferred_lang=me.preferred_lang)


@router.post("/transactions/{tx_id}/invites", status_code=201, response_model=InviteOut)
async def create_invite(
    tx_id: uuid.UUID,
    body: CreateInviteIn,
    request: Request,
    actor: Actor = Depends(tx_owner),
    db: AsyncSession = Depends(get_session),
) -> InviteOut:
    if body.role == actor.role:
        raise ApiError(422, "INVALID_ROLE", "Invite the other party, not your own role.")
    _check_lang(request, body.preferred_lang)
    await ratelimit.enforce(db, f"invite:{actor.actor_key}", limit=20, window_s=3600)

    # Lock the transaction so concurrent invite rotations serialize.
    tx = await db.get(Transaction, tx_id, with_for_update=True)
    if tx.deleted_at is not None:
        raise ApiError(404, "NOT_FOUND", "Transaction not found.")
    invitee = await db.scalar(
        select(Participant).where(Participant.transaction_id == tx_id, Participant.role == body.role)
    )
    if invitee is None:
        owner = await db.get(Participant, actor.participant_id)
        invitee = Participant(
            transaction_id=tx_id, role=body.role, preferred_lang=body.preferred_lang or owner.preferred_lang
        )
        db.add(invitee)
        await db.flush()
    elif body.preferred_lang:
        invitee.preferred_lang = body.preferred_lang

    # Rotating an invite revokes any earlier unused link for that role.
    await db.execute(
        update(Capability)
        .where(
            Capability.participant_id == invitee.id,
            Capability.scope == "invite",
            Capability.used_at.is_(None),
            Capability.revoked_at.is_(None),
        )
        .values(revoked_at=now())
    )
    token = new_token()
    expires = now() + INVITE_TTL
    db.add(
        Capability(
            token_hash=hash_token(token), participant_id=invitee.id, scope="invite", expires_at=expires
        )
    )
    db.add(
        AuditEvent(
            tx_id=tx_id,
            actor_participant_id=actor.participant_id,
            role=actor.role,
            event_type="invite_created",
            meta={"invitee_role": body.role},
        )
    )
    await db.commit()
    return InviteOut(invite_token=token, role=body.role, expires_at=expires)


@router.post("/invites/exchange", response_model=ExchangeOut)
async def exchange_invite(
    body: ExchangeIn, request: Request, db: AsyncSession = Depends(get_session)
) -> ExchangeOut:
    _check_lang(request, body.preferred_lang)
    await ratelimit.enforce(db, f"exchange:{ratelimit.client_ip(request)}", limit=30, window_s=600)

    # Single use: only one concurrent request can flip used_at from NULL.
    participant_id = await db.scalar(
        update(Capability)
        .where(
            Capability.token_hash == hash_token(body.token),
            Capability.scope == "invite",
            Capability.used_at.is_(None),
            Capability.revoked_at.is_(None),
            Capability.expires_at > now(),
        )
        .values(used_at=now())
        .returning(Capability.participant_id)
    )
    if participant_id is None:
        await db.rollback()
        raise ApiError(401, "INVITE_INVALID", "This invite link is invalid, already used, or expired.")
    participant = await db.get(Participant, participant_id)
    tx = await db.get(Transaction, participant.transaction_id)
    if tx.deleted_at is not None:
        await db.rollback()
        raise ApiError(401, "INVITE_INVALID", "This invite link is invalid, already used, or expired.")
    if body.preferred_lang:
        participant.preferred_lang = body.preferred_lang
    if body.display_name:
        participant.display_name = body.display_name

    token = new_token()
    expires = now() + SESSION_TTL
    db.add(
        Capability(
            token_hash=hash_token(token),
            participant_id=participant.id,
            scope="participant",
            expires_at=expires,
        )
    )
    db.add(
        AuditEvent(
            tx_id=tx.id,
            actor_participant_id=participant.id,
            role=participant.role,
            event_type="invite_exchanged",
        )
    )
    await notify(db, tx.id, "participant_joined", role=participant.role)
    await db.commit()
    return ExchangeOut(transaction_id=tx.id, role=participant.role, session_token=token, expires_at=expires)


@router.delete("/transactions/{tx_id}")
async def delete_transaction(
    tx_id: uuid.UUID, actor: Actor = Depends(tx_owner), db: AsyncSession = Depends(get_session)
) -> dict:
    """Revoke every link and remove recordings, transcripts, bills and notes. Cannot be undone."""
    await db.get(Transaction, tx_id, with_for_update=True)  # parent lock first
    await notify(db, tx_id, "transaction_deleted")
    await purge_transaction(db, tx_id)
    await db.commit()
    return {"id": str(tx_id), "state": "DELETED"}
