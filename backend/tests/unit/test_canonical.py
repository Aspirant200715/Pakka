import uuid

import pytest

from app.domain import canonical
from app.domain.quote import Draft, finalize
from tests.conftest import draft_body


def d(**kw):
    return finalize(Draft.model_validate(draft_body(str(uuid.uuid4()), **kw)))


def test_digest_is_stable_and_ignores_evidence_and_provenance():
    a, b = d(), d()  # different evidence ids, same terms
    assert canonical.digest(canonical.terms(a)) == canonical.digest(canonical.terms(b))


def test_digest_changes_when_any_term_changes():
    assert canonical.digest(canonical.terms(d())) != canonical.digest(canonical.terms(d(service_paise=40000)))


def test_serialization_is_sorted_compact_utf8():
    raw = canonical.serialize({"b": 1, "a": "কীবোর্ড"})
    assert raw == '{"a":"কীবোর্ড","b":1}'.encode()


def test_floats_are_refused():
    with pytest.raises(TypeError):
        canonical.serialize({"amount": 15.5})


def test_read_back_shows_a_heard_delivery_instead_of_not_agreed():
    from app.domain import readback as rb

    terms = {
        "items": [
            {
                "id": "l1",
                "label": "battery",
                "quantity": 1,
                "unit_paise": 200000,
                "line_paise": 200000,
                "estimate": False,
            }
        ],
        "tax_paise": None,
        "tax_inclusive": True,
        "discount_paise": 0,
        "declared_total_paise": None,
        "computed_total_paise": 200000,
        "delivery_date": None,
        "warranty": None,
        "unknown_fields": [],
    }
    said = {
        line["key"]: line["text"] for line in rb.render(terms, 1, "en-IN", None, "after the part arrives")
    }
    plain = {line["key"]: line["text"] for line in rb.render(terms, 1, "en-IN")}
    assert said["delivery"] == "Delivery: said “after the part arrives”, date not fixed"
    assert plain["delivery"] == "Delivery: not agreed"


def test_read_back_never_shows_a_suggested_date_as_agreed():
    from app.domain import readback as rb

    terms = {
        "items": [
            {
                "id": "l1",
                "label": "battery",
                "quantity": 1,
                "unit_paise": 200000,
                "line_paise": 200000,
                "estimate": False,
            }
        ],
        "tax_paise": None,
        "tax_inclusive": True,
        "discount_paise": 0,
        "declared_total_paise": None,
        "computed_total_paise": 200000,
        "delivery_date": "2027-01-01",
        "warranty": None,
        "unknown_fields": [],
    }
    line = {x["key"]: x["text"] for x in rb.render(terms, 1, "en-IN", None, "Friday", True)}["delivery"]
    assert line == "Delivery: 1 January 2027, suggested from “Friday”, not confirmed"
    confirmed = {x["key"]: x["text"] for x in rb.render(terms, 1, "en-IN", None, "Friday", False)}["delivery"]
    assert confirmed == "Delivery: 1 January 2027"
