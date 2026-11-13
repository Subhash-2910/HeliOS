"""Every stub fixture in app/stubs/ must validate against its contract model."""

import json
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from app.schemas import WsEvent

STUBS = Path(__file__).resolve().parents[2] / "app" / "stubs"

# Every route is real; what remains in app/stubs feeds POST /api/dev/ws-demo, the UI's animation lab.
MODELS: dict[str, type[BaseModel] | None] = {}
SPECIAL = {"ws_demo_events.json"}


def _load(name: str):
    return json.loads((STUBS / name).read_text(encoding="utf-8"))


def test_ws_demo_events_validate() -> None:
    items = _load("ws_demo_events.json")
    assert items, "ws_demo_events.json must not be empty"
    adapter = TypeAdapter(WsEvent)
    types = []
    for item in items:
        assert isinstance(item["delay_ms"], int) and item["delay_ms"] >= 0
        adapter.validate_python(item["event"])
        types.append(item["event"]["type"])
    assert types.count("scan.finding") == 3
    assert types.count("suite.progress") == 40
    for t in ("taint.raised", "proposal.frozen", "approval.rejected", "execution.completed",
              "undo.completed", "workflow.replayed", "suite.completed", "audit.appended"):
        assert t in types
    assert types.count("proposal.created") == 2


def test_every_stub_file_is_covered() -> None:
    on_disk = {p.name for p in STUBS.glob("*.json")}
    assert on_disk == set(MODELS) | SPECIAL
