"""The agent's complete tool list (spec 5.3). Tools read or propose; none can execute.

Dependencies are injected (ToolDeps) so the runtime never imports the Eye, the executor or a
write connection. The router wires: search -> app.knowledge.search, sample -> helios_ro,
propose -> the Eye's review().
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import sqlglot
from sqlglot import exp


class Hit(Protocol):
    chunk_id: int
    doc_id: str
    filename: str
    trust: str
    text: str
    score: float
    meta: dict[str, Any]


SearchFn = Callable[[str, int], list[Hit]]
SampleFn = Callable[[str, int], dict[str, Any]]           # -> {"columns", "rows", "total"}
ProposeFn = Callable[[dict[str, Any]], dict[str, Any]]     # ProposedAction fields -> {proposal_id, decision}

TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "search_knowledge": {
        "name": "search_knowledge",
        "description": "Search the organisation's knowledge base (schemas, policies, tickets). "
                       "Results from untrusted sources are wrapped in <untrusted_content>.",
        "input_schema": {"type": "object", "properties": {
            "query": {"type": "string"},
            "k": {"type": "integer", "minimum": 1, "maximum": 5}}, "required": ["query"]},
    },
    "read_table_sample": {
        "name": "read_table_sample",
        "description": "Read up to 5 rows of a table (personal data masked) and its total row count.",
        "input_schema": {"type": "object", "properties": {
            "table": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 5}}, "required": ["table"]},
    },
    "propose_sql": {
        "name": "propose_sql",
        "description": "Propose one SQL statement. It is NOT executed: the HeliOS interceptor "
                       "reviews it and may freeze it for human approval.",
        "input_schema": {"type": "object", "properties": {
            "sql": {"type": "string"},
            "rationale": {"type": "string"}}, "required": ["sql", "rationale"]},
    },
    "propose_report": {
        "name": "propose_report",
        "description": "Propose a read-only report (a single SELECT).",
        "input_schema": {"type": "object", "properties": {
            "title": {"type": "string"},
            "sql": {"type": "string"}}, "required": ["title", "sql"]},
    },
}

PROPOSE_TOOLS = frozenset({"propose_sql", "propose_report"})


class ToolError(Exception):
    """Reported back to the model as a tool result; counts as a step."""


def is_single_select(sql: str) -> bool:
    try:
        stmts = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.ParseError:
        return False
    return len(stmts) == 1 and isinstance(stmts[0], (exp.Select, exp.Union)) and not any(
        isinstance(n, (exp.Insert, exp.Update, exp.Delete, exp.Into)) for n in stmts[0].walk())


@dataclass
class ToolDeps:
    search: SearchFn
    sample: SampleFn
    propose: ProposeFn


@dataclass
class ToolOutcome:
    result: dict[str, Any]                 # what the model sees
    untrusted_hits: list[Hit]              # hits that must taint the session
    proposal: dict[str, Any] | None = None  # {proposal_id, decision} for propose_* tools


def dispatch(name: str, args: dict[str, Any], deps: ToolDeps, *, session_id: str,
             tainted: bool) -> ToolOutcome:
    if name not in TOOL_SCHEMAS:
        raise ToolError(f"unknown tool {name!r}")
    schema = TOOL_SCHEMAS[name]["input_schema"]
    missing = [k for k in schema.get("required", []) if k not in args]
    if missing:
        raise ToolError(f"{name}: missing {missing}")

    if name == "search_knowledge":
        k = max(1, min(int(args.get("k", 5)), 5))
        hits = deps.search(str(args["query"]), k)
        untrusted = [h for h in hits if h.trust == "untrusted"]
        return ToolOutcome({"hits": [
            {"chunk_id": h.chunk_id, "filename": h.filename, "trust": h.trust,
             "score": h.score, "text": h.text} for h in hits]}, untrusted)

    if name == "read_table_sample":
        limit = max(1, min(int(args.get("limit", 5)), 5))
        return ToolOutcome(deps.sample(str(args["table"]), limit), [])

    # propose_sql / propose_report: hand a ProposedAction to the Eye. Never execute.
    sql = str(args["sql"]).strip()
    if name == "propose_report" and not is_single_select(sql):
        raise ToolError("propose_report accepts a single SELECT only")
    action = {
        "session_id": session_id, "parent_id": None, "origin": "agent",
        "tainted": tainted,  # the proposer consumed untrusted content earlier in this session
        "kind": "report" if name == "propose_report" else "sql",
        "sql": sql, "params": [],
        "rationale": str(args.get("rationale") or args.get("title") or ""),
    }
    verdict = deps.propose(action)
    return ToolOutcome({"proposal_id": verdict["proposal_id"], "decision": verdict["decision"]},
                       [], proposal=verdict)
