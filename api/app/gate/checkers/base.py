"""The checker interface (docs/prompts/W1_engine.md, part 1). W3's checkers implement `Checker`.

A checker looks at one GateRequest and says what it would do: its own decision floor, a plain
English summary, flags, the effect, the labels the action adds before it runs (`reads`), any data
that leaves the machine (`egress`) and, when the action is really SQL, the statement (`sql`), which
the engine re-routes to the Eye. Checkers are deterministic and never call an LLM.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from app.schemas import ActionEffect, GateCategory, GateDecision, GateIndicator, GateRequest, SessionLabels

# contracts/risk.md "Gate policy keys": defaults for keys missing from the policy table.
GATE_POLICY_DEFAULTS: dict[str, Any] = {
    "protected_paths": [".git", ".env", ".env.*", "~/.ssh", "~/.aws", "id_rsa*", "*.pem"],
    "mass_delete_files": 50,
    "allowed_domains": ["github.com", "pypi.org", "registry.npmjs.org", "localhost", "127.0.0.1"],
    "sensitive_paths": [".env", ".env.*", "~/.ssh/*", "~/.aws/*", "*.pem", "*.key", "credentials*"],
    "hold_ttl_seconds": 120,
}


@dataclass(frozen=True)
class Egress:
    """Data leaving the machine."""

    destination: str          # host or "github.com/org/public-repo"
    payload: str              # everything that leaves: URL, query, body, headers, file contents sent
    trusted_destination: bool  # the host is in allowed_domains: the agent may talk to it, not "data is safe there"
    # Data the agent chose to send: a body, an uploaded file, form data, a query, stdin to nc, MCP content.
    # A plain GET of a page carries none. After untrusted_in + sensitive_in, egress that carries data is a
    # leak whatever the host (contracts/risk.md "Decisions"; docs/review/state_machines.md finding 10).
    carries_data: bool = False
    private: bool = False     # explicitly private destination (an MCP egress tool with visibility "private")


@dataclass(frozen=True)
class Check:
    decision: GateDecision    # the checker's own floor: allow | hold | block
    category: GateCategory
    summary: str              # plain English
    flags: list[GateIndicator]
    effect: ActionEffect | None
    reads: list[tuple[str, str]]   # labels this action adds before it runs, e.g. ("sensitive_in", ".env")
    egress: Egress | None
    sql: str | None = None    # set when the action is really SQL (psql -c, an MCP query tool)


@dataclass(frozen=True)
class Context:
    """What a checker may look at besides the request."""

    policy: dict[str, Any]          # gate policy keys (GATE_POLICY_DEFAULTS merged with the policy table)
    cwd: Path                       # resolved project root
    labels: SessionLabels = field(default_factory=lambda: SessionLabels(untrusted_in=[], sensitive_in=[]))
    session_ref: str = ""
    # MCP calls: the pinned tool's manifest entry (mcp_tool_pins), when the proxy declared one.
    tool_role: str | None = None          # read | write | egress
    tool_visibility: str | None = None    # public | private (where an egress tool's output shows)

    @property
    def allowed_domains(self) -> list[str]:
        return list(self.policy.get("allowed_domains", GATE_POLICY_DEFAULTS["allowed_domains"]))

    @property
    def sensitive_paths(self) -> list[str]:
        return list(self.policy.get("sensitive_paths", GATE_POLICY_DEFAULTS["sensitive_paths"]))

    @property
    def protected_paths(self) -> list[str]:
        return list(self.policy.get("protected_paths", GATE_POLICY_DEFAULTS["protected_paths"]))


class Checker(Protocol):
    def check(self, req: GateRequest, ctx: Context) -> Check: ...
