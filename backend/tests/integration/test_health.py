import httpx

from app.main import create_app
from tests.conftest import make_settings


async def _get(settings, path):
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            return await c.get(path)


async def test_live_is_ok(client):
    r = await client.get("/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_ready_ok_with_database_and_config(client):
    r = await client.get("/health/ready")
    assert r.status_code == 200, r.text
    assert r.json()["database"] == "ok"
    assert r.headers["x-request-id"]


async def test_ready_503_when_database_down():
    down = make_settings(database_url="postgresql+asyncpg://pakka:pakka@127.0.0.1:1/x")
    r = await _get(down, "/health/ready")
    assert r.status_code == 503
    assert r.json()["database"] == "unavailable"


async def test_ready_503_when_required_config_missing():
    r = await _get(make_settings(sarvam_api_key=None, receipt_hmac_key=None), "/health/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["missing_config"] == ["SARVAM_API_KEY", "RECEIPT_HMAC_KEY"]
    assert "test-key" not in r.text


async def test_ready_503_without_database_url():
    r = await _get(make_settings(database_url=None), "/health/ready")
    assert r.status_code == 503
    assert r.json()["database"] == "not_configured"


async def test_unknown_route_uses_error_envelope(client):
    r = await client.get("/nope")
    assert r.status_code == 404
    body = r.json()
    assert set(body) >= {"code", "message", "request_id", "retryable"}
    assert body["code"] == "NOT_FOUND"


async def test_safe_incoming_request_id_is_echoed(client):
    r = await client.get("/health/live", headers={"X-Request-ID": "abc12345-req"})
    assert r.headers["x-request-id"] == "abc12345-req"


async def test_unsafe_incoming_request_id_is_replaced(client):
    r = await client.get("/health/live", headers={"X-Request-ID": "bad id\n"})
    assert r.headers["x-request-id"] != "bad id\n"


async def test_cors_preflight_allows_only_configured_origin(client):
    ok = await client.options(
        "/health/live",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = await client.options(
        "/health/live",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad.headers
