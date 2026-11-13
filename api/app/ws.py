"""WebSocket hub at /ws. Envelope: {type, ts, session_id, data} (contracts/api.md)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class Hub:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._emits: set[asyncio.Task[None]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    async def handle(self, ws: WebSocket) -> None:
        self._loop = asyncio.get_running_loop()
        await ws.accept()
        self._clients.add(ws)
        try:
            while True:
                await ws.receive_text()  # clients do not send commands; keep-alive only
        except WebSocketDisconnect:
            pass
        finally:
            self._clients.discard(ws)

    async def send_envelope(self, env: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._clients):
            try:
                await ws.send_json(env)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)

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
