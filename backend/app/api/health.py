import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def live() -> dict:
    return {"status": "ok"}


@router.get("/ready")
async def ready(request: Request) -> JSONResponse:
    """Config present and a tiny DB query succeeds. Never calls Sarvam."""
    settings = request.app.state.settings
    missing = settings.missing_required()
    engine = request.app.state.engine
    database = "not_configured"
    if engine is not None:
        try:
            async with asyncio.timeout(3):
                async with engine.connect() as conn:
                    await conn.execute(text("SELECT 1"))
            database = "ok"
        except Exception:
            database = "unavailable"

    ok = not missing and database == "ok"
    body = {
        "status": "ok" if ok else "not_ready",
        "database": database,
        "missing_config": missing,
        "request_id": getattr(request.state, "request_id", None),
    }
    return JSONResponse(body, status_code=200 if ok else 503)
