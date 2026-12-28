import pytest

from app.config import normalize_database_url
from tests.conftest import make_settings


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgres://u:p@h:5432/db", "postgresql+asyncpg://u:p@h:5432/db"),
        ("postgresql://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("postgresql+asyncpg://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
    ],
)
def test_normalize_database_url(raw, expected):
    assert normalize_database_url(raw) == (expected, {})


@pytest.mark.parametrize("mode", ["allow", "prefer", "require", "verify-full"])
def test_sslmode_becomes_asyncpg_ssl_arg(mode):
    url, args = normalize_database_url(f"postgres://u:p@h/db?sslmode={mode}&x=1")
    assert url == "postgresql+asyncpg://u:p@h/db?x=1"
    assert args == {"ssl": mode}


def test_sslmode_disable_sets_no_ssl_arg():
    assert normalize_database_url("postgres://u:p@h/db?sslmode=disable")[1] == {}


def test_rejects_non_postgres_url():
    with pytest.raises(ValueError):
        normalize_database_url("sqlite+aiosqlite:///x.db")


def test_complete_settings_have_nothing_missing():
    assert make_settings().missing_required() == []


def test_missing_secrets_are_reported_by_name_only():
    missing = make_settings(sarvam_api_key=None, receipt_hmac_key="  ").missing_required()
    assert missing == ["SARVAM_API_KEY", "RECEIPT_HMAC_KEY"]


def test_receipt_key_must_differ_from_app_secret():
    missing = make_settings(app_secret="same", receipt_hmac_key="same").missing_required()
    assert missing == ["RECEIPT_HMAC_KEY (must differ from APP_SECRET)"]


def test_production_requires_origins_and_frontend_url():
    missing = make_settings(app_env="production", allowed_origins="").missing_required()
    assert missing == ["ALLOWED_ORIGINS", "FRONTEND_URL"]


def test_origins_are_split_and_trimmed():
    s = make_settings(allowed_origins=" https://a.app/ , https://b.app ")
    assert s.origins == ["https://a.app", "https://b.app"]
