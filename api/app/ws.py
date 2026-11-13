"""WebSocket hub at /ws. Envelope: {type, ts, session_id, data} (contracts/api.md)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


SEND_TIMEOUT_S = 2.0   # a client that cannot take one event in this long is dropped


class Hub:
    """Broadcasts envelopes to every connected client.

    A client that is closed, broken or stalled is dropped on its first failed send and closed in
    the background, so it reconnects; it never holds up the others (sends run concurrently, each
    bounded by SEND_TIMEOUT_S). A per-client lock keeps each client's events in emit order."""

    def __init__(self) -> None:
        self._clients: dict[WebSocket, asyncio.Lock] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._emits: set[asyncio.Task[None]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def client_count(self) -> int:
        return len(self._clients)

    async def handle(self, ws: WebSocket) -> None:
        self._loop = asyncio.get_running_loop()
        await ws.accept()
        self._clients[ws] = asyncio.Lock()
        try:
            while True:
                await ws.receive_text()  # clients do not send commands; keep-alive only
        except WebSocketDisconnect:
            pass
        except Exception:   # abrupt close, reset connection: the client is gone either way
            pass
        finally:
            self._clients.pop(ws, None)

    async def _send(self, ws: WebSocket, lock: asyncio.Lock, env: dict[str, Any]) -> bool:
        try:
            async with lock:
                if ws not in self._clients:
                    return False
                await asyncio.wait_for(ws.send_json(env), SEND_TIMEOUT_S)
            return True
        except Exception:   # closed socket, broken pipe, timeout
            return False

    async def _close_quietly(self, ws: WebSocket) -> None:
        try:
            await asyncio.wait_for(ws.close(code=1011), SEND_TIMEOUT_S)
        except Exception:
            pass

    def _drop(self, ws: WebSocket) -> None:
        if self._clients.pop(ws, None) is not None:
            task = asyncio.get_running_loop().create_task(self._close_quietly(ws))
            self._emits.add(task)
            task.add_done_callback(self._emits.discard)

    async def send_envelope(self, env: dict[str, Any]) -> None:
        clients = list(self._clients.items())
        results = await asyncio.gather(*(self._send(ws, lock, env) for ws, lock in clients))
        for (ws, _), ok in zip(clients, results):
            if not ok:
                self._drop(ws)

    async def emit(self, type_: str, data: dict[str, Any], session_id: str | None = None) -> None:
        await self.send_envelope({"type": type_, "ts": now_iso(), "session_id": session_id, "data": data})

    def bind_loop(self) -> None:
        """Remember the server's event loop so worker threads can emit (called at startup)."""
        self._loop = asyncio.get_running_loop()

    def emit_soon(self, type_: str, data: dict[str, Any], session_id: str | None = None) -> None:
        """Fire-and-forget emit for synchronous code (the Eye, the executor, the audit log).
        Works from the event-loop thread and from worker threads; a no-op when no loop is
        running (unit tests, scripts)."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = self._loop
            if loop is not None and loop.is_running():
                asyncio.run_coroutine_threadsafe(self.emit(type_, data, session_id), loop)
            return
        self._loop = loop
        task = loop.create_task(self.emit(type_, data, session_id))
        self._emits.add(task)
        task.add_done_callback(self._emits.discard)

    async def replay(self, script: list[dict[str, Any]]) -> None:
        """Send fixture events in order, honouring each item's delay_ms. Timestamps are refreshed."""
        for item in script:
            await asyncio.sleep(item.get("delay_ms", 0) / 1000)
            await self.send_envelope({**item["event"], "ts": now_iso()})

    def replay_in_background(self, script: list[dict[str, Any]]) -> None:
        task = asyncio.get_running_loop().create_task(self.replay(script))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def cancel_replays(self) -> int:
        """Stop in-flight fixture replays (called on reload, i.e. after `helios.py reset`)."""
        n = len(self._tasks)
        for t in list(self._tasks):
            t.cancel()
        return n


hub = Hub()
