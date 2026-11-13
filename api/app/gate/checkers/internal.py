"""Agent-internal tools with no outside effect (contracts/api.md, kind "other").

Claude Code plans, asks and delegates through these. They touch nothing outside the agent, so they
pass. A sub-agent started through Task or Agent sends its own tool calls through the gate.
Any other tool HeliOS cannot classify still holds as TOO_COMPLEX.
"""

from __future__ import annotations

from app.gate.checkers.base import Check, Context
from app.schemas import GateRequest

INTERNAL_TOOLS: frozenset[str] = frozenset(
    {"TodoWrite", "Task", "Agent", "Skill", "ToolSearch", "AskUserQuestion", "ExitPlanMode"})


class InternalChecker:
    def check(self, req: GateRequest, ctx: Context) -> Check:
        return Check(decision="allow", category="other", summary=f"Uses the agent's own {req.tool} tool",
                     flags=[], effect=None, reads=[], egress=None)
