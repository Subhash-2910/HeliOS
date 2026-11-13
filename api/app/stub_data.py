"""Demo event script. Fixture JSON in app/stubs/ drives POST /api/dev/ws-demo, which replays the whole demo
over the WebSocket for UI development. The numbers in it are fixture data, not constants."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

STUB_DIR = Path(__file__).resolve().parent / "stubs"


@cache
def _load(name: str) -> Any:
    return json.loads((STUB_DIR / f"{name}.json").read_text(encoding="utf-8"))


def stub(name: str) -> Any:
    """A fresh deep copy, so routes can mutate what they return."""
    return json.loads(json.dumps(_load(name)))


def ws_segment(types: set[str], *, first_n: int | None = None, skip: int = 0) -> list[dict[str, Any]]:
    """Events of the given types from ws_demo_events.json, in script order.

    `skip`/`first_n` pick one occurrence out of repeated types (e.g. the two
    proposal.created events: safer alternative, then re-preview).
    """
    items = [e for e in stub("ws_demo_events") if e["event"]["type"] in types][skip:]
    return items[:first_n] if first_n is not None else items


class StubState:
    """The only mutable stub state: whether an out-of-band edit is pending."""

    chaos_armed: bool = False


state = StubState()
