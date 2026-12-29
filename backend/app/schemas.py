import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Role = Literal["customer", "provider"]
Lang = Annotated[str, StringConstraints(pattern=r"^[a-z]{2}-IN$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ConsentIn(Strict):
    accepted: Literal[True]  # never prechecked: the client must send an explicit true
    version: str = Field(min_length=1, max_length=40)


class CreateTransactionIn(Strict):
    owner_role: Role
    owner_lang: Lang
    display_name: str | None = Field(default=None, max_length=80)
    consent: ConsentIn
    teachback: bool = False  # the customer must say the agreed total back before confirming


class CreateTransactionOut(BaseModel):
    transaction_id: uuid.UUID
    role: Role
    owner_token: str
    expires_at: datetime


class CreateInviteIn(Strict):
    role: Role
    preferred_lang: Lang | None = None


class InviteOut(BaseModel):
    invite_token: str
    role: Role
    expires_at: datetime


class ExchangeIn(Strict):
    token: str = Field(min_length=20, max_length=100)
    preferred_lang: Lang | None = None
    display_name: str | None = Field(default=None, max_length=80)


class ExchangeOut(BaseModel):
    transaction_id: uuid.UUID
    role: Role
    session_token: str
    expires_at: datetime


class UpdateMeIn(Strict):
    preferred_lang: Lang


class ParticipantView(BaseModel):
    role: Role
    preferred_lang: str
    display_name: str | None
    joined: bool


class MeView(BaseModel):
    role: Role
    scope: Literal["owner", "participant"]
    preferred_lang: str


class TransactionView(BaseModel):
    id: uuid.UUID
    state: str
    created_at: datetime
    me: MeView
    participants: list[ParticipantView]
    current_version_id: uuid.UUID | None
    approved_version_id: uuid.UUID | None
    teachback: bool = False
    draft: dict | None = None  # owner only
