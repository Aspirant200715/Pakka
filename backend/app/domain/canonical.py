"""Canonical quote terms and their digest (blueprint p.8).

Only semantic terms are hashed: integer paise, ISO dates, sorted keys, stable line order, UTF-8,
no floats and no translated display text. Evidence spans, provenance and review notes are kept
next to the version as annotations; they explain the terms but are not part of what was agreed.
"""

import hashlib
import json

from app.domain.quote import Draft

SERIALIZER_VERSION = 1


def terms(draft: Draft) -> dict:
    return {
        "schema_version": draft.schema_version,
        "currency": draft.currency,
        "items": [
            {
                "id": i.id,
                "label": i.label,
                "quantity": i.quantity,
                "unit_paise": i.unit_paise,
                "line_paise": i.line_paise,
                "estimate": i.estimate,
            }
            for i in draft.items
        ],
        "tax_paise": draft.tax_paise,
        "tax_inclusive": draft.tax_inclusive,
        "discount_paise": draft.discount_paise,
        "declared_total_paise": draft.declared_total_paise,
        "computed_total_paise": draft.computed_total_paise,
        "delivery_date": draft.delivery.due_date.isoformat()
        if draft.delivery and draft.delivery.due_date
        else None,
        "warranty": (
            {"value": draft.warranty.value, "unit": draft.warranty.unit, "scope": draft.warranty.scope}
            if draft.warranty
            else None
        ),
        "unknown_fields": sorted(draft.unknown_fields),
    }


def annotations(draft: Draft) -> dict:
    return {
        "items": {
            i.id: {
                "evidence": [s.model_dump(mode="json") for s in i.evidence],
                "provenance": i.provenance.model_dump(mode="json"),
                "review": i.review,
            }
            for i in draft.items
        },
        "delivery": draft.delivery.model_dump(mode="json") if draft.delivery else None,
        "warranty_evidence": [s.model_dump(mode="json") for s in draft.warranty.evidence]
        if draft.warranty
        else [],
        "issues": draft.issues,
    }


def serialize(value: dict) -> bytes:
    def no_floats(obj):
        if isinstance(obj, float):
            raise TypeError("floats are not allowed in canonical terms")
        if isinstance(obj, dict):
            for v in obj.values():
                no_floats(v)
        elif isinstance(obj, list):
            for v in obj:
                no_floats(v)

    no_floats(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: dict) -> str:
    return hashlib.sha256(serialize(value)).hexdigest()
