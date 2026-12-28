from app.domain.compare import compare, propose_mapping

TERMS = {
    "items": [
        {
            "id": "l1",
            "label": "keyboard replacement",
            "quantity": 1,
            "unit_paise": 150000,
            "line_paise": 150000,
        },
        {"id": "l2", "label": "service", "quantity": 1, "unit_paise": 30000, "line_paise": 30000},
    ],
    "computed_total_paise": 180000,
    "tax_inclusive": True,
}


def bill(*lines):
    rows = [
        {"id": f"b{i + 1}", "label": lbl, "quantity": q, "unit_paise": p // q, "line_paise": p}
        for i, (lbl, q, p) in enumerate(lines)
    ]
    return {"lines": rows, "computed_total_paise": sum(r["line_paise"] for r in rows), "issues": []}


def mapping_for(b):
    props = propose_mapping(TERMS["items"], b["lines"])
    return {p["bill_line_id"]: p["quote_line_id"] for p in props if not p["needs_review"]}, {
        p["bill_line_id"] for p in props if p["needs_review"]
    }


def test_demo_case_extra_cleaning_is_flagged_with_exact_delta():
    b = bill(("Keyboard replacement", 1, 150000), ("Service charge", 1, 30000), ("Cleaning", 1, 40000))
    m, open_ = mapping_for(b)
    assert m == {"b1": "l1", "b2": "l2", "b3": None} and not open_
    r = compare(TERMS, b, m, open_)
    assert [row["status"] for row in r["rows"]] == ["MATCHED", "MATCHED", "EXTRA"]
    assert r["delta_paise"] == 40000 and r["resolved"] is False
    assert r["rows"][2]["reason"] == "Not in the agreed quote."


def test_identical_bill_is_resolved():
    b = bill(("keyboard replacement", 1, 150000), ("service", 1, 30000))
    m, open_ = mapping_for(b)
    r = compare(TERMS, b, m, open_)
    assert r["resolved"] is True and r["delta_paise"] == 0


def test_changed_amount_and_missing_line():
    b = bill(("Keyboard replacement", 1, 170000))
    m, open_ = mapping_for(b)
    r = compare(TERMS, b, m, open_)
    statuses = {row["status"]: row for row in r["rows"]}
    assert statuses["CHANGED"]["changes"] == ["amount"]
    assert statuses["MISSING"]["quote_line_id"] == "l2"
    assert r["delta_paise"] == -10000


def test_many_to_one_needs_review():
    b = bill(("keyboard replacement", 1, 150000), ("keyboard replacement", 1, 150000))
    props = propose_mapping(TERMS["items"], b["lines"])
    assert all(p["needs_review"] for p in props if p["quote_line_id"] == "l1")


def test_weak_similarity_needs_review_and_unknown_blocks_resolution():
    b = bill(("Keyboard cleaning kit", 1, 150000), ("service", 1, 30000))
    m, open_ = mapping_for(b)
    r = compare(TERMS, b, m, open_ | {"b1"})
    assert r["rows"][0]["status"] == "UNKNOWN" and r["resolved"] is False


def test_unclear_tax_never_resolves():
    terms = {**TERMS, "tax_inclusive": None}
    b = bill(("keyboard replacement", 1, 150000), ("service", 1, 30000))
    m, open_ = mapping_for(b)
    r = compare(terms, b, m, open_)
    assert r["resolved"] is False and r["notes"]
