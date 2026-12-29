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


async def test_unhandled_error_hides_stack_from_client(caplog):
    app = create_app(make_settings())

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret detail")

    # Starlette re-raises after the 500 is sent; a real server just logs it.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/boom")
    assert r.status_code == 500
    assert r.json()["code"] == "INTERNAL_ERROR"
    assert "secret detail" not in r.text
    assert any(rec.exc_info for rec in caplog.records if rec.getMessage() == "unhandled_error")


async def test_server_error_keeps_cors_headers():
    # Without CORS headers the browser hides a 500 and the app wrongly tells the user they are offline.
    app = create_app(make_settings())

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret detail")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/boom", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 500
    assert r.json()["code"] == "INTERNAL_ERROR"
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
