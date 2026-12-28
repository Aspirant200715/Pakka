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
