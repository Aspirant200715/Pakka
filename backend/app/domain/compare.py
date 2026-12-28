"""Deterministic bill-to-quote comparison.

Mapping first: exact normalized labels, then a unique strong word overlap; anything ambiguous,
duplicated (many-to-one) or weak is left for a person to confirm. AI suggestions may propose a
mapping but never the arithmetic. Amounts are compared only after a mapping is accepted, and the
delta is recomputed here from integer paise. Wording is neutral: a difference is "not previously
approved", never an accusation.
"""

import re
import unicodedata
from typing import Literal

Status = Literal["MATCHED", "CHANGED", "EXTRA", "MISSING", "UNKNOWN"]
_WORD = re.compile(r"\w+", re.UNICODE)
_FILLER = {"charge", "charges", "fee", "fees", "the", "and", "of", "for", "new"}


def tokens(label: str) -> set[str]:
    text = unicodedata.normalize("NFKC", label).casefold()
    return {w for w in _WORD.findall(text) if w not in _FILLER} or set(_WORD.findall(text))


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def propose_mapping(quote_items: list[dict], bill_lines: list[dict]) -> list[dict]:
    """One proposal per bill line: {bill_line_id, quote_line_id|None, method, confidence, needs_review}."""
    proposals = []
    for line in bill_lines:
        exact = [q for q in quote_items if tokens(q["label"]) == tokens(line["label"])]
        if len(exact) == 1:
            proposals.append(_p(line, exact[0]["id"], "exact", 1.0, False))
            continue
        scored = sorted(((similarity(q["label"], line["label"]), q["id"]) for q in quote_items), reverse=True)
        best, second = (scored + [(0.0, None), (0.0, None)])[:2]
        if best[0] >= 0.5 and best[0] - second[0] >= 0.2:
            proposals.append(_p(line, best[1], "similar", round(best[0], 2), best[0] < 0.8))
        elif best[0] >= 0.34:
            proposals.append(_p(line, best[1], "similar", round(best[0], 2), True))
        else:
            proposals.append(_p(line, None, "none", 0.0, False))
    # Many-to-one: two bill lines claiming one quote line always need a person.
    counts: dict[str, int] = {}
    for p in proposals:
        if p["quote_line_id"]:
            counts[p["quote_line_id"]] = counts.get(p["quote_line_id"], 0) + 1
    for p in proposals:
        if p["quote_line_id"] and counts[p["quote_line_id"]] > 1:
            p["needs_review"] = True
    return proposals


def _p(line: dict, quote_id: str | None, method: str, confidence: float, review: bool) -> dict:
    return {
        "bill_line_id": line["id"],
        "quote_line_id": quote_id,
        "method": method,
        "confidence": confidence,
        "needs_review": review,
    }


def compare(terms: dict, bill: dict, mapping: dict[str, str | None], unresolved: set[str]) -> dict:
    """
    terms: frozen canonical quote terms. bill: reviewed bill (lines, computed_total_paise).
    mapping: bill_line_id -> quote_line_id or None (accepted by a person or unambiguous).
    unresolved: bill line ids whose mapping still needs review (reported as UNKNOWN).
    """
    quote = {q["id"]: q for q in terms["items"]}
    used: set[str] = set()
    rows: list[dict] = []
    for line in bill["lines"]:
        bid = line["id"]
        if bid in unresolved:
            rows.append(_row("UNKNOWN", line, None, "Which quoted item is this? Confirm the match."))
            continue
        qid = mapping.get(bid)
        if qid is None or qid not in quote:
            rows.append(_row("EXTRA", line, None, "Not in the agreed quote."))
            continue
        used.add(qid)
        q = quote[qid]
        changes = []
        if line["quantity"] != q["quantity"]:
            changes.append("quantity")
        if line["line_paise"] != q["line_paise"]:
            changes.append("amount")
        if changes:
            rows.append(
                _row("CHANGED", line, q, f"Different from the agreed {' and '.join(changes)}.", changes)
            )
        else:
            rows.append(_row("MATCHED", line, q, "Same as agreed."))
    for qid, q in quote.items():
        if qid not in used and not any(r["quote_line_id"] == qid for r in rows):
            rows.append(_row("MISSING", None, q, "Agreed, but not on the bill."))

    approved_total = terms["computed_total_paise"]
    billed_total = bill["computed_total_paise"]
    notes = []
    if terms.get("tax_inclusive") is None:
        notes.append("Tax was not agreed clearly; the totals may differ by tax alone.")
    if bill.get("issues"):
        notes.append("The bill itself has unresolved reading issues.")
    statuses = {r["status"] for r in rows}
    resolved = statuses <= {"MATCHED"} and billed_total == approved_total and not notes
    return {
        "rows": rows,
        "approved_total_paise": approved_total,
        "billed_total_paise": billed_total,
        "delta_paise": billed_total - approved_total,
        "notes": notes,
        "counts": {
            s: sum(r["status"] == s for r in rows)
            for s in ("MATCHED", "CHANGED", "EXTRA", "MISSING", "UNKNOWN")
        },
        "resolved": resolved,
    }


def _row(
    status: Status, line: dict | None, q: dict | None, reason: str, changes: list[str] | None = None
) -> dict:
    return {
        "status": status,
        "bill_line_id": line["id"] if line else None,
        "quote_line_id": q["id"] if q else None,
        "label": (line or q)["label"],
        "billed_paise": line["line_paise"] if line else None,
        "billed_quantity": line["quantity"] if line else None,
        "agreed_paise": q["line_paise"] if q else None,
        "agreed_quantity": q["quantity"] if q else None,
        "changes": changes or [],
        "reason": reason,
    }
