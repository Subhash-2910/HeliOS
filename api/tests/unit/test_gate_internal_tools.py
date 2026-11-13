"""kind "other": Claude Code's agent-internal tools pass; unknown tools still hold (contracts/api.md)."""

from pathlib import Path

import pytest

from app.gate.checkers.base import Context
from app.gate.checkers.internal import INTERNAL_TOOLS
from app.gate.classify import classify, kind_of
from app.schemas import GateAgent, GateRequest


def _req(tool: str, kind: str = "other") -> GateRequest:
    return GateRequest(agent=GateAgent(kind="claude_code", name="t"), session_ref="s", tool=tool,
                       kind=kind, args={}, cwd="/tmp")  # type: ignore[arg-type]


@pytest.mark.parametrize("tool", ["TodoWrite", "Task", "Agent", "Skill", "ToolSearch", "AskUserQuestion",
                                  "ExitPlanMode"])
def test_known_internal_tools_allow(tool: str) -> None:
    assert tool in INTERNAL_TOOLS
    kind, checker = classify(_req(tool))
    assert kind == "other" and checker is not None
    check = checker.check(_req(tool), Context(policy={}, cwd=Path("/tmp")))
    assert check.decision == "allow" and check.category == "other"
    assert check.egress is None and check.reads == [] and check.sql is None


def test_internal_tool_is_recognised_whatever_kind_the_connector_guessed() -> None:
    assert kind_of(_req("TodoWrite", kind="shell")) == "other"


def test_unknown_other_tool_still_holds_as_too_complex() -> None:
    kind, checker = classify(_req("SomethingNew"))
    assert kind is None and checker is None
