from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings, normalize_database_url


def build_engine(settings: Settings) -> AsyncEngine | None:
    if not settings.database_url:
        return None
    url, connect_args = normalize_database_url(settings.database_url)
    return create_async_engine(
        url,
        connect_args={**connect_args, "timeout": 5},
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessionmaker: async_sessionmaker[AsyncSession] | None = request.app.state.sessionmaker
    if sessionmaker is None:
        from app.errors import ApiError

        raise ApiError(503, "DB_NOT_CONFIGURED", "Database is not configured.", retryable=False)
    async with sessionmaker() as session:
        yield session
