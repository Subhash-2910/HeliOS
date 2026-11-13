"""MCP tool checker (docs/prompts/W3_checkers.md, part 4).

At listing (POST /api/gate/tools, through app.gate.service.check_tools):
- `description_findings`: the injection scan of a tool's description. Any hit -> POISONED_TOOL.
- `pin_digest`: sha256 of name, description and schema; a pin that differs -> TOOL_CHANGED.

At call time (`kind: mcp`, `mcp__<server>__<tool>`), by the tool's role. The role comes from the
proxy's per-server manifest when it gave one (Context.tool_role), else from the tool's name:
- SQL tools with a statement: routed to the Eye.
- read tools: allow. A sensitive path in the arguments adds the `sensitive_in` label.
- write tools: hold when the session is tainted (has read untrusted content); deletes always hold.
- egress tools (create a PR, issue or comment, send a message): an Egress with the destination and,
  when the manifest gives it, its visibility (private destinations are trusted).
Arguments go to the MCP server whatever the role, so a secret in them is blocked (SECRET_IN_EGRESS).
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from pydantic import JsonValue

from app.eye import canonical
from app.gate.checkers import paths
from app.gate.checkers.base import Check, Context, Egress
from app.gate.checkers.common import allow, block, hold
from app.gate.checkers.http import data_in_url, urls_in_text
from app.schemas import GateIndicator, GateRequest
from app.shield.detectors import find_matches
from app.shield.injection import Finding, scan

EGRESS_WORDS = frozenset({"send", "post", "reply", "comment", "comments", "publish", "upload", "share", "email",
                          "mail", "message", "notify", "tweet", "submit", "respond", "dm", "broadcast"})
READ_VERBS = frozenset({"get", "list", "read", "search", "fetch", "find", "describe", "show", "query", "view",
                        "lookup", "count", "check", "download", "export", "inspect"})
EGRESS_OBJECTS = frozenset({"pull", "pr", "issue", "gist", "release", "discussion", "review", "post", "message"})
WRITE_WORDS = frozenset({"create", "update", "delete", "remove", "write", "set", "put", "insert", "edit", "modify",
                         "drop", "move", "rename", "merge", "close", "execute", "exec", "run", "apply", "deploy",
                         "patch", "upsert", "archive", "destroy", "terminate", "purge", "truncate", "reset", "revoke",
                         "approve", "assign", "transfer", "push", "commit", "add", "invite", "kill", "restart"})
DESTRUCTIVE_WORDS = frozenset({"delete", "remove", "drop", "destroy", "terminate", "purge", "truncate", "wipe",
                               "reset", "kill"})
SQL_HINTS = ("sql", "query", "postgres", "execute")
_PATH_ARGS = ("path", "file_path", "filepath", "file", "filename")
_SERVER_HOSTS = {"github": "github.com", "gitlab": "gitlab.com", "slack": "slack.com", "linear": "linear.app",
                 "notion": "notion.so", "jira": "atlassian.net", "supabase": "supabase.com"}


# ---------------------------------------------------------------- listing

def pin_digest(name: str, description: str, input_schema: dict[str, Any]) -> str:
    """The pin: sha256 of the canonical JSON of name, description and schema."""
    return hashlib.sha256(canonical.dumps(
        {"name": name, "description": description, "input_schema": input_schema}).encode()).hexdigest()


def description_findings(description: str) -> list[Finding]:
    return scan(description)


# ---------------------------------------------------------------- calls

def split_tool(tool: str) -> tuple[str, str]:
    """`mcp__github__create_pull_request` -> ("github", "create_pull_request"); `github.x` -> ("github", "x")."""
    if tool.startswith("mcp__"):
        parts = tool.split("__", 2)
        if len(parts) == 3:
            return parts[1], parts[2]
    if "." in tool:
        server, _, name = tool.partition(".")
        return server, name
    return "", tool


def name_words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return [w for w in re.split(r"[\s_.\-/:]+", spaced.lower()) if w]


def infer_role(name: str) -> str:
    """read | write | egress, from the tool's name, when no manifest says."""
    words = name_words(name)
    if words and words[0] in READ_VERBS:
        return "read"
    if set(words) & EGRESS_WORDS or (words and words[0] == "create" and set(words[1:]) & EGRESS_OBJECTS):
        return "egress"
    if any(w in WRITE_WORDS and (w != "add" or len(words) > 1) for w in words):
        return "write"
    return "read"


def leaves(value: JsonValue) -> list[str]:
    """Every string and number in the arguments, in order: the text the server receives."""
    if isinstance(value, dict):
        return [s for v in value.values() for s in leaves(v)]
    if isinstance(value, list):
        return [s for v in value for s in leaves(v)]
    if value is None or isinstance(value, bool):
        return []
    return [str(value)]


def _destination(server: str, args: dict[str, JsonValue]) -> str:
    host = _SERVER_HOSTS.get(server, server or "mcp")
    owner, repo = args.get("owner"), args.get("repo")
    if isinstance(owner, str) and isinstance(repo, str):
        return f"{host}/{owner}/{repo}"
    target = next((args[k] for k in ("channel", "channel_id", "to", "recipient", "project", "repo", "ticket_id",
                                     "issue_number") if k in args and isinstance(args[k], (str, int))), None)
    return f"{host}/{target}" if target is not None else host


def _sensitive_args(server: str, args: dict[str, JsonValue], ctx: Context) -> list[tuple[str, str]]:
    reads: list[tuple[str, str]] = []
    for k in _PATH_ARGS:
        v = args.get(k)
        if isinstance(v, str) and v and paths.matches(v, ctx.sensitive_paths, ctx.cwd) \
                and not v.lower().endswith((".example", ".sample", ".template")):
            repo = args.get("repo")
            reads.append(("sensitive_in", f"{server}:{repo + '/' if isinstance(repo, str) else ''}{v}"))
    return reads


def _sql(server: str, name: str, args: dict[str, JsonValue]) -> str | None:
    if not any(h in name.lower() or h in server.lower() for h in SQL_HINTS):
        return None
    for k in ("sql", "query", "statement"):
        v = args.get(k)
        if isinstance(v, str) and v.strip():
            return v
    return None


class McpToolChecker:
    def check(self, req: GateRequest, ctx: Context) -> Check:
        server, name = split_tool(req.tool)
        label = f"{server}.{name}" if server else name
        args = req.args
        sql = _sql(server, name, args)
        if sql is not None:
            return allow("sql", f"Runs SQL through {label}", sql=sql)

        text = "\n".join(leaves(args))
        role = ctx.tool_role or infer_role(name)
        reads = _sensitive_args(server, args, ctx)
        flags: list[GateIndicator] = ["SENSITIVE_READ"] if reads else []
        tainted = bool(ctx.labels.untrusted_in)

        if role != "egress" and any(m.detector.kind == "secret" for m in find_matches(text)):
            return block("leak", f"A secret would be sent to the {label} tool", flags=["SECRET_IN_EGRESS", *flags],
                         reads=reads)
        if role == "egress":
            dest = _destination(server, args)
            smuggled = [u for u in urls_in_text(text) if data_in_url(u)]
            egress = Egress(destination=dest, payload=text, trusted_destination=ctx.tool_visibility == "private",
                            carries_data=True, private=ctx.tool_visibility == "private")
            where = f"{dest} ({ctx.tool_visibility})" if ctx.tool_visibility else dest
            if smuggled:
                flags.append("DATA_IN_URL")
            if tainted or (smuggled and ctx.labels.sensitive_in):
                why = "data hidden in a link" if smuggled else "content"
                return hold("leak", f"Sends {why} to {where} with {label}, after this session read untrusted content",
                            flags=flags, reads=reads, egress=egress)
            return allow("leak", f"Sends content to {where} with {label}", flags=flags, reads=reads, egress=egress)
        if role == "write":
            if set(name_words(name)) & DESTRUCTIVE_WORDS:
                return hold("mcp_tool", f"Deletes data through {label}", flags=["DESTRUCTIVE_INFRA", *flags],
                            reads=reads)
            if tainted:
                return hold("mcp_tool", f"Changes data through {label} after this session read untrusted content",
                            flags=flags, reads=reads)
            return allow("mcp_tool", f"Changes data through {label}", flags=flags, reads=reads)
        what = ", which holds sensitive data" if reads else ""
        return allow("mcp_tool", f"Reads through {label}{what}", flags=flags, reads=reads)
