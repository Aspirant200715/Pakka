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
