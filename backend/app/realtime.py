"""Realtime change notifications over WebSocket, fanned out with Postgres LISTEN/NOTIFY.

Events are hints, not state: `{type, tx_id, ...ids}`. Clients refetch over authenticated HTTP, so
the database stays the single source of truth. NOTIFY is sent inside the writing transaction and
Postgres delivers it only after COMMIT, so nobody hears about a change that rolled back. Because
every API worker LISTENs on the same channel, a socket on any worker receives every event.
"""

import asyncio
import contextlib
import json
import logging
import uuid
from collections import defaultdict

import asyncpg
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import authenticate
from app.config import Settings, normalize_database_url
from app.errors import ApiError

log = logging.getLogger("pakka.realtime")
CHANNEL = "pakka_events"
AUTH_TIMEOUT_S = 5
HEARTBEAT_S = 25
RECHECK_S = 60
MAX_SOCKETS_PER_CAPABILITY = 4

router = APIRouter(tags=["realtime"])


async def notify(db: AsyncSession, tx_id: uuid.UUID, event: str, **ids: object) -> None:
    """Queue a notification inside the caller's transaction; delivered only if it commits."""
    payload = {"type": event, "tx_id": str(tx_id), **{k: str(v) for k, v in ids.items() if v is not None}}
    await db.execute(
        text("SELECT pg_notify(:channel, :payload)"), {"channel": CHANNEL, "payload": json.dumps(payload)}
    )


class Hub:
    """One LISTEN connection per process, fanning events out to that process's sockets."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self.per_capability: dict[uuid.UUID, int] = defaultdict(int)
        self._task: asyncio.Task | None = None
        self.connected = asyncio.Event()

    def start(self) -> None:
        if self.settings.database_url:
            self._task = asyncio.create_task(self._listen_forever())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _listen_forever(self) -> None:
        url, connect_args = normalize_database_url(self.settings.database_url)
        dsn = url.replace("postgresql+asyncpg://", "postgresql://", 1)
        delay = 1.0
        while True:
            conn = None
            try:
                conn = await asyncpg.connect(dsn, **connect_args)
                closed = asyncio.Event()
                conn.add_termination_listener(lambda _c, ev=closed: ev.set())
                await conn.add_listener(CHANNEL, self._on_notify)
                self.connected.set()
                delay = 1.0
                while not closed.is_set():
                    try:
                        await asyncio.wait_for(closed.wait(), timeout=30)
                    except TimeoutError:
                        await conn.fetchval("SELECT 1")  # detect half-open connections
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # reconnect forever; realtime is best effort, HTTP stays correct
                log.warning("listen_failed", extra={"error_type": type(exc).__name__})
            finally:
                self.connected.clear()
                if conn is not None and not conn.is_closed():
                    with contextlib.suppress(Exception):
                        await conn.close()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)

    def _on_notify(self, _conn, _pid, _channel, payload: str) -> None:
        try:
            event = json.loads(payload)
        except ValueError:
            return
        for queue in list(self.subscribers.get(event.get("tx_id", ""), ())):
            if queue.qsize() < 100:  # a stalled client never grows memory without bound
                queue.put_nowait(event)


@router.websocket("/ws")
async def events(ws: WebSocket) -> None:
    app = ws.app
    origins = app.state.settings.origins
    origin = ws.headers.get("origin")
    if origins and origin is not None and origin.rstrip("/") not in origins:
        await ws.close(code=4403)
        return
    await ws.accept()

    # The secret arrives as the first message, never in the URL.
    try:
        first = await asyncio.wait_for(ws.receive_json(), timeout=AUTH_TIMEOUT_S)
        token = first.get("token") if isinstance(first, dict) and first.get("type") == "auth" else None
        if not isinstance(token, str) or not 20 <= len(token) <= 100:
            raise ValueError("bad auth message")
        async with app.state.sessionmaker() as db:
            actor = await authenticate(token, db)
    except (TimeoutError, ValueError, ApiError, WebSocketDisconnect):
        with contextlib.suppress(Exception):
            await ws.close(code=4401)
        return

    hub: Hub = app.state.hub
    if hub.per_capability[actor.capability_id] >= MAX_SOCKETS_PER_CAPABILITY:
        await ws.close(code=4429)
        return
    hub.per_capability[actor.capability_id] += 1
    queue: asyncio.Queue = asyncio.Queue()
    key = str(actor.tx_id)
    hub.subscribers[key].add(queue)
    await ws.send_json({"type": "ready", "tx_id": key, "role": actor.role})

    async def drain_client():
        # Clients only send pings; anything else is ignored. Disconnect ends the loop.
        while True:
            await ws.receive_text()

    reader = asyncio.create_task(drain_client())
    try:
        since_check = 0.0
        while not reader.done():
            try:
                event = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_S)
                await ws.send_json(event)
            except TimeoutError:
                await ws.send_json({"type": "ping"})
                since_check += HEARTBEAT_S
            if since_check >= RECHECK_S:
                since_check = 0.0
                async with app.state.sessionmaker() as db:
                    await authenticate(token, db)  # expired or revoked capability ends the socket
    except (WebSocketDisconnect, ApiError, RuntimeError):
        pass
    finally:
        reader.cancel()
        hub.subscribers[key].discard(queue)
        if not hub.subscribers[key]:
            hub.subscribers.pop(key, None)
        hub.per_capability[actor.capability_id] -= 1
        with contextlib.suppress(Exception):
            await ws.close(code=4401)
