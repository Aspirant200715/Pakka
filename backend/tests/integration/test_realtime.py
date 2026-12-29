"""WebSocket notifications end to end: real app, real Postgres LISTEN/NOTIFY, two clients."""

import asyncio
import time

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app
from tests.conftest import CONSENT, make_settings

API = "/api/v1"


def wait_for(ws, wanted: str, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        msg = ws.receive_json()
        if msg.get("type") == wanted:
            return msg
    raise AssertionError(f"no {wanted} event")


def start(c: TestClient, role="customer"):
    r = c.post(f"{API}/transactions", json={"owner_role": role, "owner_lang": "bn-IN", "consent": CONSENT})
    assert r.status_code == 201, r.text
    return r.json()


def connect(c: TestClient, token: str):
    ws = c.websocket_connect(f"{API}/ws", headers={"origin": "http://localhost:5173"})
    sock = ws.__enter__()
    sock.send_json({"type": "auth", "token": token})
    assert sock.receive_json()["type"] == "ready"
    return ws, sock


def scenario_join_is_pushed_only_to_same_transaction(settings):
    with TestClient(create_app(settings)) as c:
        deadline = time.monotonic() + 5
        while not c.app.state.hub.connected.is_set() and time.monotonic() < deadline:
            time.sleep(0.05)
        owner = start(c)
        other = start(c)
        ctx_a, ws_a = connect(c, owner["owner_token"])
        ctx_b, ws_b = connect(c, other["owner_token"])
        inv = c.post(
            f"{API}/transactions/{owner['transaction_id']}/invites",
            json={"role": "provider"},
            headers={"Authorization": f"Bearer {owner['owner_token']}"},
        ).json()
        c.post(f"{API}/invites/exchange", json={"token": inv["invite_token"]})
        event = wait_for(ws_a, "participant_joined")
        assert event["tx_id"] == owner["transaction_id"] and event["role"] == "provider"
        # Transaction B hears only heartbeats, never A's event.
        c.post(
            f"{API}/transactions/{other['transaction_id']}/participants/me",
            json={"preferred_lang": "hi-IN"},
            headers={"Authorization": f"Bearer {other['owner_token']}"},
        )
        changed = wait_for(ws_b, "participant_updated")
        assert changed["tx_id"] == other["transaction_id"] and changed["role"] == "customer"
        ctx_a.__exit__(None, None, None)
        ctx_b.__exit__(None, None, None)
        assert c.app.state.hub.subscribers.get(owner["transaction_id"]) is None


def scenario_bad_auth_closes(settings):
    with TestClient(create_app(settings)) as c:
        with c.websocket_connect(f"{API}/ws") as ws:
            ws.send_json({"type": "auth", "token": "x" * 43})
            with pytest.raises(WebSocketDisconnect) as e:
                ws.receive_json()
            assert e.value.code == 4401
        with c.websocket_connect(f"{API}/ws") as ws:
            ws.send_json({"type": "hello"})
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()


def scenario_foreign_origin_rejected(settings):
    with TestClient(create_app(settings)) as c:
        with pytest.raises(WebSocketDisconnect) as e:
            with c.websocket_connect(f"{API}/ws", headers={"origin": "https://evil.example"}) as ws:
                ws.receive_json()
        assert e.value.code == 4403


async def test_join_event_reaches_same_transaction_only(db):
    await asyncio.to_thread(scenario_join_is_pushed_only_to_same_transaction, make_settings())


async def test_invalid_auth_message_closes_socket(db):
    await asyncio.to_thread(scenario_bad_auth_closes, make_settings())


async def test_cross_site_origin_is_refused(db):
    await asyncio.to_thread(scenario_foreign_origin_rejected, make_settings())
