"""Receipts: what Pakka can vouch for, signed so a changed record is detected.

The signed payload holds no names, labels or amounts: only the scope, the version and its digest,
the comparison digest when a bill was checked, and the time. Content SHA-256 plus HMAC-SHA256 with
a separate key (and key id) detects modification relative to this server's records. It is not an
independent digital signature, proof of payment or identity, or a legal document.
"""

import hashlib
import hmac
import json
import secrets

KINDS = ("quote_confirmed", "bill_matched")
SCOPE = {
    "quote_confirmed": "Both people confirmed this exact version of the quote.",
    "bill_matched": "The final bill was checked against the confirmed quote and every line matched.",
}


def new_public_id() -> str:
    """Opaque id for the public verify link; unrelated to the transaction id or any access token."""
    return secrets.token_urlsafe(16)


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sign(key: bytes, payload: dict) -> tuple[str, str]:
    """-> (content sha256 hex, hmac-sha256 hex over that digest)."""
    content = hashlib.sha256(canonical(payload)).hexdigest()
    return content, hmac.new(key, content.encode(), hashlib.sha256).hexdigest()


def check_code(signature: str) -> str:
    """Short code printed next to the QR: lets anyone match a paper receipt to the server record."""
    return signature[:16]


def verify(key: bytes, payload: dict, content_sha256: str, signature: str) -> bool:
    content, expected = sign(key, payload)
    return hmac.compare_digest(content, content_sha256) and hmac.compare_digest(expected, signature)
