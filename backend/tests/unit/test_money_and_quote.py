import uuid
from datetime import UTC, datetime

import pytest

from app.domain.money import (
    MoneyError,
    format_inr,
    parse_amount_phrase,
    parse_inr,
    rupees_to_paise,
)
from app.domain.quote import Draft, Item, Span, check_spans, finalize
from app.services.extraction import build_draft

EV = uuid.uuid4()


@pytest.mark.parametrize(
    ("text", "paise"),
    [
        ("1500", 150000),
        ("₹1,500", 150000),
        ("Rs. 300/-", 30000),
        ("1,50,000", 15000000),
        ("1,500.50", 150050),
        ("१५००", 150000),
        ("১৮০০ টাকা", 180000),
        ("೧೫೦೦ ರೂಪಾಯಿಗಳು", 150000),
        ("౧౫౦౦ రూపాయలు", 150000),
        ("రూ. 300", 30000),
        ("૧,૫૦૦ રૂપિયા", 150000),
        ("રૂ. ૪૦૦", 40000),
        ("0", 0),
    ],
)
def test_parse_inr(text, paise):
    assert parse_inr(text) == paise


@pytest.mark.parametrize("text", ["-100", "12.345", "abc", "", "1,5,00", "1e3", "10" * 10])
def test_parse_inr_rejects(text):
    with pytest.raises(MoneyError):
        parse_inr(text)


def test_model_numbers_use_the_same_validation():
    assert rupees_to_paise(1500) == 150000
    assert rupees_to_paise(1500.5) == 150050
    with pytest.raises(MoneyError):
        rupees_to_paise(True)
    with pytest.raises(MoneyError):
        rupees_to_paise(-1)


def test_format_inr_indian_grouping():
    assert format_inr(180000) == "1,800"
    assert format_inr(15000050) == "1,50,000.50"
    assert format_inr(5000) == "50"


def item(id="l1", unit=150000, qty=1, **kw):
    return Item(id=id, label="x", quantity=qty, unit_paise=unit, line_paise=unit * qty, **kw)


def test_line_math_must_hold():
    with pytest.raises(ValueError):
        Item(id="l1", label="x", quantity=2, unit_paise=100, line_paise=100)


def test_totals_recomputed_and_tax_never_double_counted():
    base = Draft(items=[item(), item("l2", 30000)], computed_total_paise=999)
    assert finalize(base).computed_total_paise == 180000
    inclusive = finalize(base.model_copy(update={"tax_paise": 27000, "tax_inclusive": True}))
    assert inclusive.computed_total_paise == 180000 and "tax_inclusive" not in inclusive.unknown_fields
    exclusive = finalize(base.model_copy(update={"tax_paise": 27000, "tax_inclusive": False}))
    assert exclusive.computed_total_paise == 207000


def test_unknowns_are_listed_not_zeroed():
    d = finalize(Draft(items=[item()]))
    assert d.tax_paise is None and d.tax_inclusive is None
    assert set(d.unknown_fields) == {"tax_inclusive", "tax_paise", "delivery_date", "warranty"}
    assert "It is not clear whether tax is included." in d.issues


def test_declared_total_mismatch_is_an_issue():
    d = finalize(Draft(items=[item()], declared_total_paise=200000))
    assert any("does not match" in i for i in d.issues)


def test_spans_must_match_source_text():
    text = "keyboard replacement 1500"
    good = Draft(items=[item(evidence=[Span(evidence_id=EV, start=0, end=8, quote="keyboard")])])
    check_spans(good, {EV: text})
    bad = Draft(items=[item(evidence=[Span(evidence_id=EV, start=0, end=8, quote="KEYBOARD")])])
    with pytest.raises(ValueError):
        check_spans(bad, {EV: text})
    with pytest.raises(ValueError):
        check_spans(good, {uuid.uuid4(): text})


SPOKEN = datetime(2026, 12, 29, 20, 0, tzinfo=UTC)  # 01:30 on 30 Dec in IST


def raw(items, **kw):
    base = {
        "items": items,
        "tax": {"inclusive": None, "amount_text": "", "amount_inr": None},
        "declared_total": {"amount_text": "", "amount_inr": None},
        "discount": {"amount_text": "", "amount_inr": None},
        "delivery": {"phrase": "", "relative_days": None, "absolute_date": ""},
        "warranty": {"value": None, "unit": None, "source_quote": ""},
    }
    base.update(kw)
    return base


def it(label, amount_text, amount_inr, quote, qty=1, unit=False, est=False):
    return {
        "label": label,
        "quantity": qty,
        "amount_text": amount_text,
        "amount_inr": amount_inr,
        "is_unit_price": unit,
        "is_estimate": est,
        "source_quote": quote,
    }


def test_build_draft_grounds_amounts_spans_and_ist_dates():
    text = "Keyboard replacement का ₹1500 और service charge ₹300, कल delivery, 3 महीने warranty."
    d = build_draft(
        raw(
            [
                it("keyboard replacement", "₹1500", 1500, "Keyboard replacement का ₹1500"),
                it("service charge", "₹300", 300, "service charge ₹300"),
                it("delivery", "", None, "कल delivery"),
            ],
            delivery={"phrase": "कल", "relative_days": 1, "absolute_date": ""},
            warranty={"value": 3, "unit": "months", "source_quote": "3 महीने warranty"},
        ),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    assert [i.label for i in d.items] == ["keyboard replacement", "service charge"]  # pseudo-item dropped
    assert d.computed_total_paise == 180000
    assert d.items[0].evidence[0].quote == "Keyboard replacement का ₹1500"
    assert str(d.delivery.due_date) == "2026-12-31"  # "kal" relative to 30 Dec IST, not 29 Dec UTC
    assert d.warranty.value == 3 and d.warranty.unit == "months"
    check_spans(d, {EV: text})


def test_build_draft_flags_ungrounded_amount_and_missing_source():
    text = "screen lagbhag chaar hazaar"
    d = build_draft(
        raw([it("screen", "4000", 4000, "screen costs 4000", est=True)]),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    line = d.items[0]
    assert line.unit_paise == 400000 and line.estimate and not line.evidence
    assert any("word for word" in r for r in line.review)
    assert any("estimate" in i for i in d.issues)


def test_build_draft_splits_quantity_total():
    text = "2 RAM sticks 3000"
    d = build_draft(
        raw([it("RAM stick", "3000", 3000, "2 RAM sticks 3000", qty=2)]),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    assert (d.items[0].quantity, d.items[0].unit_paise, d.items[0].line_paise) == (2, 150000, 300000)


def test_build_draft_with_no_priced_items_raises():
    with pytest.raises(ValueError):
        build_draft(raw([]), evidence_id=EV, text="hello", spoken_at=SPOKEN)


@pytest.mark.parametrize(
    ("text", "rupees"),
    [
        ("one thousand five hundred rupees", 1500),
        ("fifteen hundred", 1500),
        ("two hundred and fifty rupees", 250),
        ("एक हज़ार दो सौ रुपये", 1200),
        ("एक हजार पांच सौ", 1500),  # spelling variants without nukta or chandrabindu
        ("डेढ़ हज़ार", 1500),
        ("ढाई सौ", 250),
        ("लगभग 2000", 2000),
        ("around 2,000", 2000),
    ],
)
def test_amount_phrases_spoken_in_words_or_with_words_around_them(text, rupees):
    assert parse_amount_phrase(text) == rupees * 100


@pytest.mark.parametrize("text", ["one keyboard", "1-ಕ್ಕೆ ₹1500", "half"])
def test_amount_phrases_never_guess(text):
    with pytest.raises(MoneyError):
        parse_amount_phrase(text)


def test_build_draft_reads_amounts_spoken_in_words():
    text = "Keyboard replacement, one thousand five hundred rupees, service charge three hundred rupees."
    d = build_draft(
        raw(
            [
                it("keyboard replacement", "one thousand five hundred rupees", None, "Keyboard replacement"),
                it("service charge", "three hundred rupees", None, "service charge three hundred rupees"),
            ]
        ),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    assert [i.line_paise for i in d.items] == [150000, 30000]
    assert not any(i.review for i in d.items)  # read from the transcript itself, not from the model


def test_build_draft_never_keeps_tax_as_an_item():
    text = "Screen replacement 4,500 rupees. GST 810 rupees extra."
    d = build_draft(
        raw(
            [
                it("screen replacement", "4,500", 4500, "Screen replacement 4,500"),
                it("GST", "810", 810, "GST 810"),
            ],
            tax={"inclusive": False, "amount_text": "810", "amount_inr": 810},
        ),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    assert [i.label for i in d.items] == ["screen replacement"]
    assert d.tax_paise == 81000 and d.computed_total_paise == 531000  # not 6,120: GST counted once


def test_build_draft_tax_item_fills_missing_tax_amount():
    text = "Screen 4500, GST 810 extra"
    d = build_draft(
        raw(
            [it("screen", "4500", 4500, "Screen 4500"), it("GST", "810", 810, "GST 810")],
            tax={"inclusive": False, "amount_text": "", "amount_inr": None},
        ),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    assert d.tax_paise == 81000 and d.computed_total_paise == 531000


@pytest.mark.parametrize(
    ("phrase", "days"),
    [("two days", 2), ("in 2 days", 2), ("दो दिन में", 2), ("ಎರಡು ದಿನದಲ್ಲಿ", 2), ("రెండు రోజుల్లో", 2), ("দুদিনে", 2)],
)
def test_build_draft_reads_in_n_days_when_the_model_leaves_it_empty(phrase, days):
    text = f"Battery 2000, ready {phrase}"
    d = build_draft(
        raw(
            [it("battery", "2000", 2000, "Battery 2000")],
            delivery={"phrase": phrase, "relative_days": None, "absolute_date": ""},
        ),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    assert (d.delivery.due_date - datetime(2026, 12, 30).date()).days == days


def test_build_draft_drops_a_mislabelled_tax_line():
    # Seen live: told that tax is never an item, the model relabelled "GST 810" as "service charge".
    text = "Screen बदलने का 4500 रुपये। GST 810 रुपये अलग से।"
    d = build_draft(
        raw(
            [
                it("screen replacement", "4500", 4500, "Screen बदलने का 4500 रुपये"),
                it("service charge", "810", 810, "GST 810 रुपये अलग से"),
            ],
            tax={"inclusive": False, "amount_text": "810", "amount_inr": 810},
        ),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    assert [i.label for i in d.items] == ["screen replacement"]
    assert d.computed_total_paise == 531000


def test_build_draft_keeps_a_real_line_that_mentions_tax():
    text = "Screen 4500 including GST, cleaning 810, GST 810"
    d = build_draft(
        raw(
            [
                it("screen", "4500", 4500, "Screen 4500 including GST"),
                it("cleaning", "810", 810, "cleaning 810"),
            ],
            tax={"inclusive": False, "amount_text": "GST 810", "amount_inr": 810},
        ),
        evidence_id=EV,
        text=text,
        spoken_at=SPOKEN,
    )
    # "cleaning 810" equals the tax but its words do not name a tax; "screen ... GST" names it but is not 810.
    assert [i.label for i in d.items] == ["screen", "cleaning"]


@pytest.mark.parametrize(
    "quote", ["Battery মোটামুটি 2000", "ಬ್ಯಾಟರಿ ಸುಮಾರು 2000", "around 2000", "बैटरी लगभग 2000"]
)
def test_build_draft_marks_estimates_from_the_words_said(quote):
    d = build_draft(raw([it("battery", "2000", 2000, quote)]), evidence_id=EV, text=quote, spoken_at=SPOKEN)
    assert d.items[0].estimate


@pytest.mark.parametrize(
    "quote", ["দুটো RAM stick, প্রতিটা 1200", "બે રેમ સ્ટિક, દરેકના 1200", "two RAM sticks, 1200 each"]
)
def test_build_draft_reads_each_as_a_unit_price(quote):
    # Seen live: the model said quantity 2 but missed "each", which would have halved the price.
    d = build_draft(
        raw([it("RAM stick", "1200", 1200, quote, qty=2)]), evidence_id=EV, text=quote, spoken_at=SPOKEN
    )
    assert (d.items[0].unit_paise, d.items[0].line_paise) == (120000, 240000)


@pytest.mark.parametrize(
    ("phrase", "date"),
    [("Ready by Friday", "2027-01-01"), ("शुक्रवार तक", "2027-01-01"), ("ಶುಕ್ರವಾರದೊಳಗೆ", "2027-01-01")],
)
def test_build_draft_resolves_a_weekday_and_asks_to_confirm_it(phrase, date):
    # SPOKEN is 01:30 on Wednesday 30 Dec in IST; the next Friday is 1 Jan.
    d = build_draft(
        raw(
            [it("battery", "2000", 2000, "Battery 2000")],
            delivery={"phrase": phrase, "relative_days": None, "absolute_date": ""},
        ),
        evidence_id=EV,
        text=f"Battery 2000, {phrase}",
        spoken_at=SPOKEN,
    )
    assert str(d.delivery.due_date) == date and d.delivery.needs_confirmation
    assert "Confirm the delivery date." in d.issues


def test_a_mentioned_delivery_without_a_date_is_kept_and_flagged():
    d = build_draft(
        raw(
            [it("battery", "2000", 2000, "Battery 2000")],
            delivery={"phrase": "after the part arrives", "relative_days": None, "absolute_date": ""},
        ),
        evidence_id=EV,
        text="Battery 2000, after the part arrives",
        spoken_at=SPOKEN,
    )
    assert d.delivery.due_date is None and d.delivery.source_phrase == "after the part arrives"
    assert "Delivery was mentioned but no date is set." in d.issues


def test_build_draft_reads_a_weekday_the_model_put_in_the_date_field():
    # Seen live: the model wrote "Friday" as absolute_date, which is not a date.
    d = build_draft(
        raw(
            [it("battery", "2000", 2000, "Battery 2000")],
            delivery={"phrase": "Friday", "relative_days": None, "absolute_date": "Friday"},
        ),
        evidence_id=EV,
        text="Battery 2000, ready by Friday",
        spoken_at=SPOKEN,
    )
    assert str(d.delivery.due_date) == "2027-01-01" and d.delivery.needs_confirmation
