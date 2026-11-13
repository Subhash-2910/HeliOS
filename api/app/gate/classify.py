"""Map a tool call to its kind and checker (docs/prompts/W1_engine.md, part 2).

Bash -> shell; Read, Glob, Grep -> file_read; Write, Edit, MultiEdit, NotebookEdit -> file_write;
WebFetch -> http; mcp__<server>__<tool> (or kind "mcp" from the MCP proxy) -> mcp;
kind "sql" -> sql; agent-internal tools (TodoWrite, Task, ...) -> other.
Anything else: None (the engine holds it as TOO_COMPLEX).
"""

from __future__ import annotations

from app.gate.checkers import stubs
from app.gate.checkers.base import Checker
from app.gate.checkers.internal import INTERNAL_TOOLS, InternalChecker
from app.schemas import ActionKind, GateRequest

# W3 swaps these for the real checkers.
CHECKERS: dict[str, Checker] = {
    "shell": stubs.ShellStub(),
    "file_read": stubs.FileReadStub(),
    "file_write": stubs.FileWriteStub(),
    "http": stubs.HttpStub(),
    "mcp": stubs.McpStub(),
    "sql": stubs.SqlStub(),
    "other": InternalChecker(),
}

_TOOLS: dict[str, ActionKind] = {
    "Bash": "shell",
    "Read": "file_read", "Glob": "file_read", "Grep": "file_read",
    "Write": "file_write", "Edit": "file_write", "MultiEdit": "file_write", "NotebookEdit": "file_write",
    "WebFetch": "http",
}


def kind_of(req: GateRequest) -> ActionKind | None:
    if req.tool in INTERNAL_TOOLS:
        return "other"
    if req.tool in _TOOLS:
        return _TOOLS[req.tool]
    if req.tool.startswith("mcp__") or req.kind == "mcp":
        return "mcp"
    if req.kind == "sql":
        return "sql"
    return None


def classify(req: GateRequest) -> tuple[ActionKind | None, Checker | None]:
    kind = kind_of(req)
    return kind, (CHECKERS.get(kind) if kind else None)
