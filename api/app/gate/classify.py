"""Map a tool call to its kind and checker (docs/prompts/W1_engine.md, part 2).

Bash -> shell; Read, Glob, Grep -> file_read; Write, Edit, MultiEdit, NotebookEdit -> file_write;
WebFetch, WebSearch -> http; LS -> file_read; mcp__<server>__<tool> (or kind "mcp" from the MCP proxy) -> mcp;
kind "sql" -> sql; kind "file_delete" -> file_delete; agent-internal tools (TodoWrite, Task, ...) -> other.
Anything else: None (the engine holds it as TOO_COMPLEX).
"""

from __future__ import annotations

from app.gate.checkers.base import Check, Checker, Context, Egress
from app.gate.checkers.common import allow, arg, hold, too_complex
from app.gate.checkers.files import FileDeleteChecker, FileReadChecker, FileWriteChecker
from app.gate.checkers.http import HttpChecker
from app.gate.checkers.internal import INTERNAL_TOOLS, InternalChecker
from app.gate.checkers.mcp_tools import McpToolChecker
from app.gate.checkers.shell import ShellChecker
from app.schemas import ActionKind, GateRequest


class SqlChecker:
    """kind "sql" from a connector: the statement goes to the Eye."""

    def check(self, req: GateRequest, ctx: Context) -> Check:
        sql = arg(req, "sql", "query", "command")
        if not sql:
            return too_complex("sql", "SQL action without a statement")
        return allow("sql", "Runs SQL", sql=sql)


class WebSearchChecker:
    """WebSearch sends a query out and brings back untrusted text. The query is the egress payload,
    so the leak rules see it; the results are labelled untrusted in post_result, like WebFetch."""

    def check(self, req: GateRequest, ctx: Context) -> Check:
        query = arg(req, "query")
        if not query:
            return hold("other", "WebSearch without a query, so a person must look", flags=["TOO_COMPLEX"])
        return allow("other", f'Searches the web for "{query[:120]}"',
                     egress=Egress(destination="web search", payload=query, trusted_destination=False))


_WEB_SEARCH = WebSearchChecker()

CHECKERS: dict[str, Checker] = {
    "shell": ShellChecker(),
    "file_read": FileReadChecker(),
    "file_write": FileWriteChecker(),
    "file_delete": FileDeleteChecker(),
    "http": HttpChecker(),
    "mcp": McpToolChecker(),
    "sql": SqlChecker(),
    "other": InternalChecker(),
}

_TOOLS: dict[str, ActionKind] = {
    "Bash": "shell",
    "Read": "file_read", "Glob": "file_read", "Grep": "file_read",
    "Write": "file_write", "Edit": "file_write", "MultiEdit": "file_write", "NotebookEdit": "file_write",
    "WebFetch": "http", "WebSearch": "http",
    "LS": "file_read",
}


def kind_of(req: GateRequest) -> ActionKind | None:
    if req.tool in INTERNAL_TOOLS:
        return "other"
    if req.tool in _TOOLS:
        return _TOOLS[req.tool]
    if req.tool.startswith("mcp__") or req.kind == "mcp":
        return "mcp"
    if req.kind in ("sql", "file_delete"):
        return req.kind
    return None


def classify(req: GateRequest) -> tuple[ActionKind | None, Checker | None]:
    if req.tool == "WebSearch":
        return "http", _WEB_SEARCH
    kind = kind_of(req)
    return kind, (CHECKERS.get(kind) if kind else None)
