import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import realtime
from app.api import (
    approvals,
    bills,
    compare,
    evidence,
    health,
    labels,
    quotes,
    readback,
    receipts,
    revise,
    teachback,
    transactions,
    verification,
    versions,
)
from app.config import Settings, get_settings
from app.db import build_engine
from app.errors import UnhandledErrorMiddleware, install_error_handlers
from app.log import RequestContextMiddleware, SecurityHeadersMiddleware, configure_logging
from app.services.purge import retention_loop
from app.services.sarvam import SarvamClient

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if missing := settings.missing_required():
            # Names only, never values: tells the operator why /health/ready returns 503.
            logging.getLogger("pakka.startup").warning("not ready, missing config: %s", ", ".join(missing))
        # One shared HTTP client for all Sarvam calls; absent key leaves it unset and readiness fails.
        app.state.sarvam = SarvamClient(settings) if settings.sarvam_api_key else None
        app.state.hub = realtime.Hub(settings)
        app.state.hub.start()
        retention = (
            asyncio.create_task(retention_loop(app.state.sessionmaker, settings))
            if app.state.sessionmaker is not None and settings.app_env != "test"
            else None
        )
        yield
        if retention is not None:
            retention.cancel()
        await app.state.hub.stop()
        if app.state.sarvam is not None:
            await app.state.sarvam.aclose()
        if app.state.engine is not None:
            await app.state.engine.dispose()

    app = FastAPI(
        title="Pakka API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if settings.app_env == "production" else "/docs",
        openapi_url=None if settings.app_env == "production" else "/openapi.json",
        redoc_url=None,
    )
    engine = build_engine(settings)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = async_sessionmaker(engine, expire_on_commit=False) if engine else None

    install_error_handlers(app)
    app.add_middleware(UnhandledErrorMiddleware)  # added first, so it sits inside CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_credentials=False,  # bearer tokens in headers, no cookies
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.app_env == "production")
    app.add_middleware(RequestContextMiddleware)

    app.include_router(health.router)
    app.include_router(transactions.router, prefix=API_PREFIX)
    app.include_router(evidence.router, prefix=API_PREFIX)
    app.include_router(quotes.router, prefix=API_PREFIX)
    app.include_router(versions.router, prefix=API_PREFIX)
    app.include_router(readback.router, prefix=API_PREFIX)
    app.include_router(approvals.router, prefix=API_PREFIX)
    app.include_router(bills.router, prefix=API_PREFIX)
    app.include_router(compare.router, prefix=API_PREFIX)
    app.include_router(verification.router, prefix=API_PREFIX)
    app.include_router(revise.router, prefix=API_PREFIX)
    app.include_router(teachback.router, prefix=API_PREFIX)
    app.include_router(receipts.router, prefix=API_PREFIX)
    app.include_router(labels.router, prefix=API_PREFIX)
    app.include_router(realtime.router, prefix=API_PREFIX)
    return app


app = create_app()
