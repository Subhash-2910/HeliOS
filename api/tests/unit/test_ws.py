"""The WebSocket hub survives clients that drop, die or stall mid-run (spec 8.2 hardening).

Fake sockets stand in for Starlette's WebSocket so every failure mode is deterministic.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from fastapi import WebSocketDisconnect

from app import ws as ws_module
from app.ws import Hub


class FakeSocket:
    """send_json fails after `fail_after` sends (a closed socket) or never returns (`hang`)."""

    def __init__(self, *, fail_after: int | None = None, hang: bool = False,
                 receive_error: BaseException | None = None) -> None:
        self.sent: list[dict[str, Any]] = []
        self.fail_after, self.hang, self.receive_error = fail_after, hang, receive_error
        self.accepted = False
        self.closed = asyncio.Event()

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, env: dict[str, Any]) -> None:
        if self.hang:
            await asyncio.sleep(3600)
        if self.fail_after is not None and len(self.sent) >= self.fail_after:
            raise RuntimeError('Cannot call "send" once a close message has been sent.')
        self.sent.append(env)

    async def receive_text(self) -> str:
        if self.receive_error is not None:
            raise self.receive_error
        await self.closed.wait()
        raise WebSocketDisconnect(1000)

    async def close(self, code: int = 1000) -> None:
        self.closed.set()


def script(n: int) -> list[dict[str, Any]]:
    return [{"delay_ms": 0, "event": {"type": "audit.appended", "ts": "", "session_id": None,
                                      "data": {"seq": i}}} for i in range(n)]


def seqs(sock: FakeSocket) -> list[int]:
    return [e["data"]["seq"] for e in sock.sent]


async def connect(hub: Hub, *socks: FakeSocket) -> list[asyncio.Task[None]]:
    tasks = [asyncio.create_task(hub.handle(s)) for s in socks]   # type: ignore[arg-type]
    for _ in range(5):
        await asyncio.sleep(0)
    assert hub.client_count == len(socks)
    return tasks


async def settle(tasks: list[asyncio.Task[None]], *socks: FakeSocket) -> None:
    for s in socks:
        s.closed.set()
    await asyncio.wait_for(asyncio.gather(*tasks), 2)


def test_dead_client_during_replay_is_dropped_and_the_other_gets_every_event() -> None:
    async def main() -> None:
        hub = Hub()
        alive, dead = FakeSocket(), FakeSocket(fail_after=2)
        tasks = await connect(hub, alive, dead)
        await hub.replay(script(6))
        assert seqs(alive) == list(range(6)) and seqs(dead) == [0, 1]
        assert hub.client_count == 1
        assert all(e["ts"] for e in alive.sent)                      # timestamps refreshed
        await asyncio.sleep(0.05)
        assert dead.closed.is_set()                                  # told to go away, so it reconnects
        await settle(tasks, alive)
        assert hub.client_count == 0

    asyncio.run(main())


def test_dead_client_during_emit_is_dropped() -> None:
    async def main() -> None:
        hub = Hub()
        alive, dead = FakeSocket(), FakeSocket(fail_after=0)
        tasks = await connect(hub, alive, dead)
        for i in range(3):
            await hub.emit("audit.appended", {"seq": i})
        assert seqs(alive) == [0, 1, 2] and dead.sent == [] and hub.client_count == 1
        await settle(tasks, alive, dead)

    asyncio.run(main())


def test_a_stalled_client_does_not_hold_up_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ws_module, "SEND_TIMEOUT_S", 0.1)

    async def main() -> None:
        hub = Hub()
        alive, stuck = FakeSocket(), FakeSocket(hang=True)
        tasks = await connect(hub, alive, stuck)
        t0 = time.perf_counter()
        for i in range(5):
            await hub.emit("audit.appended", {"seq": i})
        assert time.perf_counter() - t0 < 1.0                        # one timeout, then it is gone
        assert seqs(alive) == list(range(5)) and hub.client_count == 1
        await settle(tasks, alive, stuck)

    asyncio.run(main())


@pytest.mark.parametrize("error", [WebSocketDisconnect(1006), RuntimeError("abrupt close"),
                                   ConnectionResetError("peer reset")])
def test_handle_cleans_up_on_disconnect_and_on_other_errors(error: BaseException) -> None:
    async def main() -> None:
        hub = Hub()
        sock = FakeSocket(receive_error=error)
        await asyncio.wait_for(hub.handle(sock), 1)                  # type: ignore[arg-type]  # returns, no raise
        assert sock.accepted and hub.client_count == 0
        await hub.emit("audit.appended", {"seq": 0})                 # nobody left: still fine
        assert sock.sent == []

    asyncio.run(main())


def test_emit_soon_from_a_worker_thread_after_a_client_dropped() -> None:
    async def main() -> None:
        hub = Hub()
        hub.bind_loop()
        alive, dead = FakeSocket(), FakeSocket(fail_after=0)
        tasks = await connect(hub, alive, dead)
        for i in range(3):
            await asyncio.to_thread(hub.emit_soon, "audit.appended", {"seq": i})
        for _ in range(100):
            if len(alive.sent) == 3:
                break
            await asyncio.sleep(0.01)
        assert seqs(alive) == [0, 1, 2] and hub.client_count == 1
        await settle(tasks, alive, dead)

    asyncio.run(main())


def test_concurrent_emits_reach_each_client_in_order() -> None:
    async def main() -> None:
        hub = Hub()
        a, b = FakeSocket(), FakeSocket()
        tasks = await connect(hub, a, b)
        for i in range(20):
            hub.emit_soon("audit.appended", {"seq": i})
        for _ in range(100):
            if len(a.sent) == len(b.sent) == 20:
                break
            await asyncio.sleep(0.01)
        assert seqs(a) == seqs(b) == list(range(20))
        await settle(tasks, a, b)

    asyncio.run(main())
