import pytest

from app.domain.bill import Bill, BillLine, finalize_bill, from_ocr


def test_from_ocr_parses_lines_and_totals():
    bill = from_ocr(
        {
            "line_items": [
                {"description": "Keyboard replacement", "amount": 1500},
                {"description": "Service charge", "amount": 300},
                {"description": "Cleaning", "quantity": 1, "amount": 400},
            ],
            "total_amount": 2200,
        }
    )
    assert [(line.label, line.line_paise) for line in bill.lines] == [
        ("Keyboard replacement", 150000),
        ("Service charge", 30000),
        ("Cleaning", 40000),
    ]
    assert bill.computed_total_paise == 220000 and bill.issues == []


def test_unreadable_values_are_flagged_not_guessed():
    bill = from_ocr(
        {"line_items": [{"description": "Fan", "amount": None}, {"description": "", "amount": 50}]}
    )
    assert bill.lines[0].line_paise == 0 and "amount could not be read" in bill.lines[0].review
    assert bill.lines[1].label == "Unreadable line"


def test_printed_total_mismatch_is_an_issue_and_not_corrected():
    bill = from_ocr({"line_items": [{"description": "A", "amount": 100}], "total_amount": 150})
    assert any("does not match" in i for i in bill.issues)
    assert bill.printed_total_paise == 15000


def test_tax_printed_separately_is_added():
    bill = from_ocr(
        {"line_items": [{"description": "A", "amount": 1000}], "tax_amount": 180, "total_amount": 1180}
    )
    assert bill.computed_total_paise == 118000 and bill.issues == []


def test_quantity_split_and_bad_quantity():
    bill = from_ocr(
        {
            "line_items": [
                {"description": "RAM", "quantity": 2, "amount": 3000},
                {"description": "X", "quantity": 3, "amount": 100},
            ]
        }
    )
    assert (bill.lines[0].quantity, bill.lines[0].unit_paise) == (2, 150000)
    assert bill.lines[1].quantity == 1 and bill.lines[1].review


def test_nothing_readable_returns_none():
    assert from_ocr({}) is None
    assert from_ocr({"line_items": [{"description": "", "amount": None}]}) is None


def test_line_math_enforced():
    with pytest.raises(ValueError):
        BillLine(id="b1", label="x", quantity=2, unit_paise=100, line_paise=100)
    assert (
        finalize_bill(
            Bill(lines=[BillLine(id="b1", label="x", quantity=1, unit_paise=5, line_paise=5)])
        ).computed_total_paise
        == 5
    )
