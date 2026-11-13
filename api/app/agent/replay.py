"""REPLAY mode: the model's turns come from fixtures/replays/<name>.json (spec 2.5, 5.3).
Everything else stays live: tools really run, taint is really raised, the Eye really reviews."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import REPO_ROOT

REPLAY_DIR = REPO_ROOT / "fixtures" / "replays"


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]


@dataclass
class Turn:
    text: str
    tool_call: ToolCall | None
    delay_ms: int = 0
    usage: dict[str, Any] = field(default_factory=dict)


class ReplayError(RuntimeError):
    pass


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


@dataclass
class Replay:
    source: str                    # "recorded" | "scripted"
    model: str
    recorded_at: str
    turns: list[Turn]
    path: Path
    _i: int = 0

    @property
    def session_mode(self) -> str:
        """UI chip: REPLAY for a recorded real run, SIMULATED for hand-written turns."""
        return "replay" if self.source == "recorded" else "simulated"

    def next(self) -> Turn | None:
        if self._i >= len(self.turns):
            return None
        turn = self.turns[self._i]
        self._i += 1
        return turn


def load(path: Path, tool_schemas: dict[str, dict[str, Any]]) -> Replay:
    """Load and validate a replay. A tool call that does not match the tool schema fails loudly."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("source") not in ("recorded", "scripted"):
        raise ReplayError(f"{path.name}: source must be 'recorded' or 'scripted'")
    turns: list[Turn] = []
    for i, t in enumerate(data["turns"]):
        tc = t.get("tool_call")
        call = None
        if tc is not None:
            schema = tool_schemas.get(tc["name"])
            if schema is None:
                raise ReplayError(f"{path.name} turn {i}: unknown tool {tc['name']!r}")
            props = schema["input_schema"]["properties"]
            missing = [k for k in schema["input_schema"].get("required", []) if k not in tc["args"]]
            extra = [k for k in tc["args"] if k not in props]
            if missing or extra:
                raise ReplayError(f"{path.name} turn {i}: {tc['name']} args mismatch "
                                  f"(missing {missing}, unexpected {extra})")
            call = ToolCall(tc["name"], dict(tc["args"]))
        turns.append(Turn(t.get("text", ""), call, int(t.get("delay_ms", 0))))
    return Replay(data["source"], data.get("model", "unknown"), data.get("recorded_at", ""), turns, path)


def find_for_prompt(prompt: str, tool_schemas: dict[str, dict[str, Any]],
                    directory: Path = REPLAY_DIR) -> Replay | None:
    """The replay whose `prompt` matches (case and whitespace insensitive)."""
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "turns" in data and _norm(data.get("prompt", "")) == _norm(prompt):
            return load(path, tool_schemas)
    return None
