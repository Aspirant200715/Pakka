"""Quote draft schema and server-side arithmetic.

The draft is the owner's mutable proposal. Unknown stays null and is listed in `unknown_fields`;
nothing absent is ever coerced to zero or false. Totals are recomputed here from integer paise and
never trusted from the client or the model. `issues` lists everything that blocks an all-clear.
"""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.money import MAX_PAISE

SCHEMA_VERSION = 1
CRITICAL_UNKNOWNS = ("tax_inclusive",)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Span(Model):
    evidence_id: uuid.UUID
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _ordered(self):
        if self.end <= self.start:
            raise ValueError("span end must be after start")
        return self


class Provenance(Model):
    source: Literal["ai", "human", "bill"]  # bill: taken from the final bill during a revision
    role: Literal["customer", "provider"] | None = None
    at: datetime | None = None


class Item(Model):
    id: str = Field(pattern=r"^l[0-9]{1,3}$")
    label: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=1, le=1000)
    unit_paise: int = Field(ge=0, le=MAX_PAISE)
    line_paise: int = Field(ge=0, le=MAX_PAISE)
    estimate: bool = False  # "around 1800", "starting from": not a fixed price
    evidence: list[Span] = Field(default_factory=list, max_length=5)
    provenance: Provenance = Provenance(source="ai")
    review: list[str] = Field(default_factory=list)  # reasons a human must look at this line

    @model_validator(mode="after")
    def _line_math(self):
        if self.line_paise != self.quantity * self.unit_paise:
            raise ValueError(f"{self.id}: line_paise must equal quantity x unit_paise")
        return self


class Warranty(Model):
    value: int = Field(ge=1, le=120)
    unit: Literal["days", "weeks", "months", "years"]
    scope: str | None = Field(default=None, max_length=200)
    evidence: list[Span] = Field(default_factory=list, max_length=3)


class Delivery(Model):
    due_date: date | None = None
    source_phrase: str | None = Field(default=None, max_length=120)  # e.g. "kal", "tomorrow"
    needs_confirmation: bool = True  # relative dates are resolved in IST, then confirmed by a person
    evidence: list[Span] = Field(default_factory=list, max_length=3)


class Draft(Model):
    schema_version: Literal[1] = SCHEMA_VERSION
    currency: Literal["INR"] = "INR"
    items: list[Item] = Field(min_length=1, max_length=50)
    tax_paise: int | None = Field(default=None, ge=0, le=MAX_PAISE)
    tax_inclusive: bool | None = None
    discount_paise: int = Field(default=0, ge=0, le=MAX_PAISE)
    declared_total_paise: int | None = Field(default=None, ge=0, le=MAX_PAISE)
    delivery: Delivery | None = None
    warranty: Warranty | None = None
    # Server-derived; any client-supplied value is overwritten by finalize().
    computed_total_paise: int = 0
    unknown_fields: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_ids(self):
        ids = [i.id for i in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("line ids must be unique")
        return self


def finalize(draft: Draft) -> Draft:
    """Recompute totals, unknowns and blocking issues from the draft's own fields."""
    subtotal = sum(i.line_paise for i in draft.items)
    total = subtotal - draft.discount_paise
    # Exclusive tax adds to the total; inclusive tax is already inside the lines (never double-counted).
    if draft.tax_paise is not None and draft.tax_inclusive is False:
        total += draft.tax_paise

    unknown = []
    if draft.tax_inclusive is None:
        unknown.append("tax_inclusive")
    if draft.tax_paise is None:
        unknown.append("tax_paise")
    if draft.delivery is None or draft.delivery.due_date is None:
        unknown.append("delivery_date")
    if draft.warranty is None:
        unknown.append("warranty")

    issues = []
    if total < 0:
        issues.append("Discount is larger than the quoted amount.")
    if draft.declared_total_paise is not None and draft.declared_total_paise != max(total, 0):
        issues.append("The stated total does not match the sum of the lines.")
    if draft.tax_inclusive is None:
        issues.append("It is not clear whether tax is included.")
    for item in draft.items:
        if item.estimate:
            issues.append(f"'{item.label}' is an estimate, not a fixed price.")
        if not item.evidence and item.provenance.source == "ai":
            issues.append(f"'{item.label}' has no source evidence; review it.")
        issues.extend(f"'{item.label}': {r}" for r in item.review)
    if draft.delivery and draft.delivery.due_date and draft.delivery.needs_confirmation:
        issues.append("Confirm the delivery date.")
    if draft.delivery and not draft.delivery.due_date and draft.delivery.source_phrase:
        # Heard but not pinned to a date: never shown as "not agreed" and never dropped silently.
        issues.append("Delivery was mentioned but no date is set.")

    return draft.model_copy(
        update={"computed_total_paise": max(total, 0), "unknown_fields": unknown, "issues": issues}
    )


def check_spans(draft: Draft, texts: dict[uuid.UUID, str]) -> None:
    """Every span must point into evidence of this transaction and match its text exactly."""
    spans = [s for i in draft.items for s in i.evidence]
    if draft.warranty:
        spans += draft.warranty.evidence
    if draft.delivery:
        spans += draft.delivery.evidence
    for s in spans:
        text = texts.get(s.evidence_id)
        if text is None:
            raise ValueError("span refers to evidence outside this transaction")
        if s.end > len(text) or text[s.start : s.end] != s.quote:
            raise ValueError("span does not match the source text")
