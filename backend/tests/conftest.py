import asyncio
import os
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.main import create_app

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://pakka:pakka@localhost:5432/pakka_test"
)


def make_settings(**overrides) -> Settings:
    values = {
        "app_env": "test",
        "database_url": TEST_DATABASE_URL,
        "sarvam_api_key": "test-key",
        "app_secret": "test-app-secret",
        "receipt_hmac_key": "test-receipt-key",
        "allowed_origins": "http://localhost:5173",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
async def client(settings):
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
async def migrated_engine():
    """Real Postgres test database migrated to head once per session."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["database_url"] = TEST_DATABASE_URL
    # env.py runs its own event loop, so migrate from a worker thread.
    await asyncio.to_thread(command.upgrade, cfg, "head")
    engine = create_async_engine(TEST_DATABASE_URL)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db(migrated_engine):
    """Session on a clean database; every table is truncated after the test."""
    sessionmaker = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with sessionmaker() as session:
        yield session
    async with migrated_engine.begin() as conn:
        sql = "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
        tables = (await conn.execute(text(sql))).scalars()
        await conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def api(db, settings):
    """HTTP client against the app on the migrated test database (tables truncated after each test)."""
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


CONSENT = {"accepted": True, "version": "v1"}


async def start_tx(api, role="customer", lang="bn-IN") -> dict:
    r = await api.post(
        "/api/v1/transactions", json={"owner_role": role, "owner_lang": lang, "consent": CONSENT}
    )
    assert r.status_code == 201, r.text
    return r.json()


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def join(api, owner: dict, role="provider", lang="kn-IN") -> dict:
    tx = owner["transaction_id"]
    inv = await api.post(
        f"/api/v1/transactions/{tx}/invites", json={"role": role}, headers=bearer(owner["owner_token"])
    )
    assert inv.status_code == 201, inv.text
    r = await api.post(
        "/api/v1/invites/exchange", json={"token": inv.json()["invite_token"], "preferred_lang": lang}
    )
    assert r.status_code == 200, r.text
    return r.json()


QUOTE_TEXT = "keyboard replacement 1500, service 300, kal delivery, 3 months warranty, GST included"


def draft_body(evidence_id: str, *, service_paise: int = 30000) -> dict:
    return {
        "items": [
            {
                "id": "l1",
                "label": "keyboard replacement",
                "quantity": 1,
                "unit_paise": 150000,
                "line_paise": 150000,
                "evidence": [
                    {"evidence_id": evidence_id, "start": 0, "end": 25, "quote": "keyboard replacement 1500"}
                ],
            },
            {
                "id": "l2",
                "label": "service",
                "quantity": 1,
                "unit_paise": service_paise,
                "line_paise": service_paise,
                "evidence": [{"evidence_id": evidence_id, "start": 27, "end": 38, "quote": "service 300"}],
            },
        ],
        "tax_paise": 0,
        "tax_inclusive": True,
        "warranty": {"value": 3, "unit": "months"},
        "delivery": {"due_date": "2026-12-31", "source_phrase": "kal", "needs_confirmation": False},
    }


async def make_draft(api, owner: dict, **kw) -> dict:
    tx, h = owner["transaction_id"], bearer(owner["owner_token"])
    ev = (
        await api.post(
            f"/api/v1/transactions/{tx}/evidence", data={"kind": "text", "text": QUOTE_TEXT}, headers=h
        )
    ).json()["evidence_id"]
    cur = (await api.get(f"/api/v1/transactions/{tx}", headers=h)).json()
    lock = await api.get(f"/api/v1/transactions/{tx}/draft", headers=h)
    lock_version = lock.json()["lock_version"] if lock.status_code == 200 else 0
    r = await api.post(
        f"/api/v1/transactions/{tx}/draft",
        json={"draft": draft_body(ev, **kw), "expected_lock_version": lock_version},
        headers=h,
    )
    assert r.status_code == 200, r.text
    assert cur["id"] == tx
    return r.json()


async def propose(api, owner: dict, expected=None, key: str | None = None, **body):
    import uuid as _uuid

    return await api.post(
        f"/api/v1/transactions/{owner['transaction_id']}/versions",
        json={"expected_current_version_id": expected, **body},
        headers={**bearer(owner["owner_token"]), "Idempotency-Key": key or _uuid.uuid4().hex},
    )


class NoopVoice:
    """Sarvam stand-in for read-back: no translation, fake audio."""

    async def aclose(self):
        pass

    async def translate(self, text, *, source, target):
        return text

    async def speak(self, text, *, language, speaker=None):
        from app.services.sarvam import Speech

        return Speech(audio=b"RIFFfakeWAVE", mime="audio/wav", request_id=None)


async def seen(api, token: str, version_id: str) -> str:
    """Open the read-back like the UI does and return the shown-content hash."""
    r = await api.get(f"/api/v1/versions/{version_id}/readback", headers=bearer(token))
    assert r.status_code == 200, r.text
    return r.json()["sha256"]


async def approve(api, token: str, version: dict, key: str | None = None, **over):
    import uuid as _uuid

    body = {
        "digest": version["sha256"],
        "shown_content_hash": await seen(api, token, version["id"]),
        "confirm": True,
        "consent_version": "v1",
        **over,
    }
    return await api.post(
        f"/api/v1/versions/{version['id']}/approvals",
        json=body,
        headers={**bearer(token), "Idempotency-Key": key or _uuid.uuid4().hex},
    )


async def confirmed_quote(api):
    """Owner + joined provider + a version both have confirmed. Uses NoopVoice for read-back."""
    api._transport.app.state.sarvam = NoopVoice()
    owner = await start_tx(api)
    provider = await join(api, owner)
    await make_draft(api, owner)
    v = (await propose(api, owner)).json()
    assert (await approve(api, owner["owner_token"], v)).status_code == 200
    assert (await approve(api, provider["session_token"], v)).status_code == 200
    return owner, provider, v


def png_bytes() -> bytes:
    import struct
    import zlib

    raw = b"\x00\xff\xff\xff"

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
