"""Final bill: untrusted OCR candidate -> human-reviewed lines with provenance.

Amounts are parsed by code from what Document AI returned; anything that cannot be read is kept
for review rather than guessed. A printed total that disagrees with the line sum is flagged, and
the original evidence is never "corrected".
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.money import MAX_PAISE, MoneyError, rupees_to_paise
from app.domain.quote import Provenance

# What we ask Document AI to extract from a bill photo or PDF.
OCR_SCHEMA = {
    "type": "object",
    "properties": {
        "line_items": {
            "type": "array",
            "description": (
                "One entry per billed row: parts, labour, services, charges. Exclude subtotal and total rows."
            ),
            "items": {
                "type": "object",
                "properties": {
                    "description": {
                        "type": "string",
                        "description": "Item, part or service exactly as printed",
                    },
                    "quantity": {"type": "number", "description": "Quantity if printed, else 1"},
                    "amount": {"type": "number", "description": "Row amount in INR as printed"},
                },
            },
        },
        "tax_amount": {"type": "number", "description": "Total GST or tax in INR if printed separately"},
        "total_amount": {"type": "number", "description": "Grand total payable in INR as printed"},
    },
}
OCR_INSTRUCTIONS = (
    "Read only what is printed or handwritten. Use null for anything you cannot read. Do not compute totals."
)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BillLine(Model):
    id: str = Field(pattern=r"^b[0-9]{1,3}$")
    label: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=1, le=1000)
    unit_paise: int = Field(ge=0, le=MAX_PAISE)
    line_paise: int = Field(ge=0, le=MAX_PAISE)
    provenance: Provenance = Provenance(source="ai")
    review: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _math(self):
        if self.line_paise != self.quantity * self.unit_paise:
            raise ValueError(f"{self.id}: line_paise must equal quantity x unit_paise")
        return self


class Bill(Model):
    lines: list[BillLine] = Field(min_length=1, max_length=60)
    tax_paise: int | None = Field(default=None, ge=0, le=MAX_PAISE)
    printed_total_paise: int | None = Field(default=None, ge=0, le=MAX_PAISE)
    computed_total_paise: int = 0
    issues: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self):
        ids = [line.id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("bill line ids must be unique")
        return self


def finalize_bill(bill: Bill) -> Bill:
    lines_total = sum(line.line_paise for line in bill.lines)
    # Tax printed separately is added; if the printed total already includes it the check below says so.
    computed = lines_total + (bill.tax_paise or 0)
    issues: list[str] = []
    if bill.printed_total_paise is not None and bill.printed_total_paise not in (computed, lines_total):
        issues.append("The printed total does not match the sum of the lines.")
    for line in bill.lines:
        issues.extend(f"'{line.label}': {r}" for r in line.review)
    total = bill.printed_total_paise if bill.printed_total_paise in (computed, lines_total) else computed
    return bill.model_copy(update={"computed_total_paise": total, "issues": issues})


def _paise(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return rupees_to_paise(value)
    except MoneyError:
        return None


def from_ocr(result: dict) -> Bill | None:
    """Document AI extract result -> candidate bill. Returns None when nothing usable was read."""
    lines: list[BillLine] = []
    for row in (result.get("line_items") or [])[:60]:
        if not isinstance(row, dict):
            continue
        label = str(row.get("description") or "").strip()[:120]
        amount = _paise(row.get("amount"))
        if not label and amount is None:
            continue
        review: list[str] = []
        qty_raw = row.get("quantity")
        qty = (
            int(qty_raw)
            if isinstance(qty_raw, (int, float)) and float(qty_raw).is_integer() and 1 <= qty_raw <= 1000
            else 1
        )
        if amount is None:
            review.append("amount could not be read")
            amount = 0
        if not label:
            label = "Unreadable line"
            review.append("description could not be read")
        if qty > 1 and amount % qty:
            review.append("row amount does not divide by quantity; check it")
            qty = 1
        unit = amount // qty
        lines.append(
            BillLine(
                id=f"b{len(lines) + 1}",
                label=label,
                quantity=qty,
                unit_paise=unit,
                line_paise=unit * qty,
                review=review,
            )
        )
    if not lines:
        return None
    return finalize_bill(
        Bill(
            lines=lines,
            tax_paise=_paise(result.get("tax_amount")),
            printed_total_paise=_paise(result.get("total_amount")),
        )
    )


BillState = Literal["OCR_PENDING", "NEEDS_REVIEW", "REVIEWED", "FAILED"]
