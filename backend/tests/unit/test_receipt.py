from app.domain import receipt as rc

PAYLOAD = {
    "receipt_version": 1,
    "public_id": "abc",
    "kind": "quote_confirmed",
    "version_no": 1,
    "version_sha256": "0" * 64,
}


def test_sign_and_verify():
    content, sig = rc.sign(b"key-1", PAYLOAD)
    assert rc.verify(b"key-1", PAYLOAD, content, sig)
    assert rc.check_code(sig) == sig[:16]


def test_any_change_or_other_key_fails():
    content, sig = rc.sign(b"key-1", PAYLOAD)
    assert not rc.verify(b"key-1", {**PAYLOAD, "version_no": 2}, content, sig)
    assert not rc.verify(b"key-2", PAYLOAD, content, sig)
    assert not rc.verify(b"key-1", PAYLOAD, content, "f" * 64)


def test_public_ids_are_opaque_and_unique():
    ids = {rc.new_public_id() for _ in range(200)}
    assert len(ids) == 200 and all(len(i) >= 20 for i in ids)
