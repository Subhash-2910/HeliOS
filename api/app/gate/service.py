"""The gate engine (docs/prompts/W1_engine.md, parts 4 to 6).

    submit(GateRequest) -> GateVerdict             POST /api/gate
    post_result(GateResult) -> GateResultResponse  POST /api/gate/result

plus the store behind the other gate routes (list, get, approve, deny, tools, agents).
`bind(conn)` points the engine at the app store; main.py does this at startup. Verdicts come from
fixed rules only. Nothing here imports the executor: SQL holds are approved on the proposals route.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ulid import ULID

from app import audit, eye
from app.approvals import signature
from app.errors import ApiError
from app.eye import canonical
from app.gate import custom_rules, memory, remote_tree, rules
from app.gate import sql as gate_sql
from app.gate.checkers import mcp_tools
from app.gate.checkers.base import GATE_POLICY_DEFAULTS, Check, Context
from app.gate.checkers.common import too_complex
from app.gate.classify import classify
from app.schemas import (
    AgentCounts, AgentSummary, CustomRule, CustomRuleImportRequest, GateAction, GateActionStatus, GateAgent,
    GateDecision, GatePolicy, GateRequest, GateResult, GateResultResponse, GateToolCheck, GateToolsRequest, GateToolsResponse, GateVerdict, SessionLabels,
)
from app.shield import injection
from app.ws import hub

_STATUS: dict[str, GateActionStatus] = {"allow": "allowed", "hold": "held", "block": "blocked"}
_AUDIT = {"allowed": "gate.allowed", "held": "gate.held", "blocked": "gate.blocked", "approved": "gate.approved",
          "denied": "gate.denied", "expired": "gate.expired"}
_conn: sqlite3.Connection | None = None
_lock = threading.RLock()


# ---------------------------------------------------------------- plumbing

def bind(conn: sqlite3.Connection) -> None:
    """Point the engine at the app store. Waits for any gate call in progress, so the caller may close
    the previous connection once this returns (POST /api/dev/reload does)."""
    global _conn
    with _lock:
        _conn = conn


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        from app.db_app import init_db
        _conn = init_db()
    return _conn


def _now(fine: bool = False) -> str:
    fmt = "%Y-%m-%dT%H:%M:%S.%fZ" if fine else "%Y-%m-%dT%H:%M:%SZ"
    return datetime.now(UTC).strftime(fmt)


def gate_policy(c: sqlite3.Connection) -> dict[str, Any]:
    keys = tuple(GATE_POLICY_DEFAULTS)
    stored = {r["key"]: json.loads(r["value"]) for r in c.execute(
        f"SELECT key, value FROM policy WHERE key IN ({','.join('?' * len(keys))})", keys)}
    return {k: stored.get(k, v) for k, v in GATE_POLICY_DEFAULTS.items()}


def request_hash(req: GateRequest) -> str:
    """SHA-256 of the canonical JSON of the GateRequest (contracts/canonical.md)."""
    return hashlib.sha256(canonical.dumps(req.model_dump(mode="json")).encode()).hexdigest()


def _touch_session(c: sqlite3.Connection, agent: GateAgent, session_ref: str) -> None:
    now = _now()
    c.execute("INSERT INTO gate_sessions (session_ref, agent_kind, agent_name, first_seen, last_seen)"
              " VALUES (?, ?, ?, ?, ?) ON CONFLICT(session_ref) DO UPDATE SET last_seen = excluded.last_seen,"
              " agent_kind = excluded.agent_kind, agent_name = excluded.agent_name",
              (session_ref, agent.kind, agent.name, now, now))


def _action(row: sqlite3.Row) -> GateAction:
    return GateAction(verdict=GateVerdict.model_validate_json(row["verdict"]),
                      request=GateRequest.model_validate_json(row["request"]),
                      status=row["status"], created_at=row["created_at"])


def _set_status(c: sqlite3.Connection, action_id: str, status: GateActionStatus, actor: str,
                extra: dict[str, Any] | None = None) -> GateAction:
    c.execute("UPDATE gate_actions SET status = ? WHERE id = ?", (status, action_id))
    c.commit()
    row = c.execute("SELECT * FROM gate_actions WHERE id = ?", (action_id,)).fetchone()
    action = _action(row)
    audit.append(c, actor, _AUDIT[status], action_id, {"session_ref": row["session_ref"], **(extra or {})})
    hub.emit_soon("gate.updated", action.model_dump(mode="json"))
    return action


def agent_summary(c: sqlite3.Connection, session_ref: str) -> AgentSummary | None:
    s = c.execute("SELECT * FROM gate_sessions WHERE session_ref = ?", (session_ref,)).fetchone()
    if s is None:
        return None
    counts = {"allow": 0, "hold": 0, "block": 0}
    for r in c.execute("SELECT json_extract(verdict, '$.decision') AS d, count(*) AS n FROM gate_actions"
                       " WHERE session_ref = ? GROUP BY d", (session_ref,)):
        if r["d"] in counts:
            counts[r["d"]] = r["n"]
    return AgentSummary(agent=GateAgent(kind=s["agent_kind"], name=s["agent_name"]), session_ref=session_ref,
                        first_seen=s["first_seen"], last_seen=s["last_seen"],
                        labels=memory.labels(c, session_ref), counts=AgentCounts(**counts))


def _announce_labels(c: sqlite3.Connection, session_ref: str) -> None:
    summary = agent_summary(c, session_ref)
    if summary is not None:
        hub.emit_soon("session.labels", summary.model_dump(mode="json"))


# ---------------------------------------------------------------- expiry and SQL sync

def expire_due(c: sqlite3.Connection) -> None:
    """Lazily mark held actions past expires_at as expired (final)."""
    now = _now()
    due = c.execute("SELECT id, verdict FROM gate_actions WHERE status = 'held' AND expires_at IS NOT NULL"
                    " AND expires_at <= ?", (now,)).fetchall()
    for r in due:
        proposal_id = json.loads(r["verdict"]).get("proposal_id")
        if proposal_id:
            if _sql_hold_rearmed(c, r["id"], proposal_id, now):
                continue
            p = c.execute("SELECT status FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
            if p is not None and p["status"] in ("approved", "executed", "killed"):
                continue   # decided on the proposals route: _sync_sql mirrors it
        _set_status(c, r["id"], "expired", "system")


def _sql_hold_rearmed(c: sqlite3.Connection, action_id: str, proposal_id: str, now: str) -> bool:
    """A preview re-arms the proposal with a new window: copy it and keep the hold."""
    p = c.execute("SELECT expires_at FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
    if p is None or not p["expires_at"] or p["expires_at"] <= now:
        return False
    verdict = json.loads(c.execute("SELECT verdict FROM gate_actions WHERE id = ?", (action_id,)).fetchone()[0])
    verdict["expires_at"] = p["expires_at"]   # the feed reads the expiry from the stored verdict
    c.execute("UPDATE gate_actions SET expires_at = ?, verdict = ? WHERE id = ?",
              (p["expires_at"], json.dumps(verdict), action_id))
    c.commit()
    return True


def _sync_sql(c: sqlite3.Connection, row: sqlite3.Row) -> sqlite3.Row:
    """A held SQL action follows its Eye proposal (approved on the proposals route)."""
    if row["status"] != "held":
        return row
    proposal_id = json.loads(row["verdict"]).get("proposal_id")
    if not proposal_id:
        return row
    p = c.execute("SELECT status FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
    status: GateActionStatus | None = None
    if p is not None:
        status = {"approved": "approved", "executed": "approved", "killed": "denied",
                  "expired": "expired"}.get(p["status"])  # type: ignore[assignment]
    if status:
        _set_status(c, row["id"], status, "system", {"proposal_id": proposal_id})
        return c.execute("SELECT * FROM gate_actions WHERE id = ?", (row["id"],)).fetchone()
    return row


# ---------------------------------------------------------------- submit

def _approved_match(c: sqlite3.Connection, session_ref: str, action_hash: str) -> str | None:
    # A SQL hold (proposal_id set) is approved on the proposals route and HeliOS runs it itself, so it
    # must never vouch for a later identical call: that call is reviewed again as a new proposal.
    row = c.execute("SELECT id FROM gate_actions WHERE session_ref = ? AND action_hash = ? AND status = 'approved'"
                    " AND json_extract(verdict, '$.proposal_id') IS NULL"
                    " AND expires_at > ? ORDER BY created_at DESC LIMIT 1", (session_ref, action_hash, _now())).fetchone()
    return row["id"] if row else None


def _pin_flag(c: sqlite3.Connection, req: GateRequest) -> str | None:
    """'poisoned' or 'changed' when this MCP call targets a flagged tool pin; None otherwise (SQLite only)."""
    if not req.tool.startswith("mcp__"):
        return None
    parts = req.tool.split("__", 2)
    if len(parts) != 3:
        return None
    row = c.execute("SELECT flag FROM mcp_tool_flags WHERE server = ? AND tool = ?", (parts[1], parts[2])).fetchone()
    return row["flag"] if row else None


def _manifest(c: sqlite3.Connection, req: GateRequest) -> tuple[str | None, str | None]:
    """(role, visibility) the MCP proxy declared for this tool, if it is pinned."""
    server, name = mcp_tools.split_tool(req.tool)
    if not server or not (req.tool.startswith("mcp__") or req.kind == "mcp"):
        return None, None
    row = c.execute("SELECT role, visibility FROM mcp_tool_pins WHERE server = ? AND tool = ?", (server, name)).fetchone()
    return (row["role"], row["visibility"]) if row else (None, None)


def submit(req: GateRequest) -> GateVerdict:
    with _lock:
        return _submit(conn(), req)


def _submit(c: sqlite3.Connection, req: GateRequest) -> GateVerdict:
    action_id = f"act_{ULID()}"
    # The project's file list from a hook on another laptop: used for this check only, never stored.
    req, tree = remote_tree.split(req)
    _touch_session(c, req.agent, req.session_ref)
    policy = gate_policy(c)
    cwd = Path(req.cwd).expanduser() if req.cwd else Path.cwd()
    labels_before = memory.labels(c, req.session_ref)
    role, visibility = _manifest(c, req)
    shadow = remote_tree.build(tree) if tree is not None and req.cwd and not cwd.is_dir() else None
    ctx = Context(policy=policy, cwd=shadow.root if shadow else cwd, labels=labels_before,
                  session_ref=req.session_ref, tool_role=role, tool_visibility=visibility)

    _, checker = classify(req)
    token = remote_tree.ACTIVE.set((remote_tree.PathMap(req.cwd, shadow.root), shadow)) if shadow and req.cwd else None
    try:
        check: Check = checker.check(req, ctx) if checker else too_complex(
            "other", f"HeliOS does not know what {req.tool} does, so a person must look")
    finally:
        if token is not None:
            remote_tree.ACTIVE.reset(token)

    new_label = False
    for label, ref in check.reads:
        new_label = memory.add(c, req.session_ref, label, ref, action_id) or new_label
    history = memory.history(c, req.session_ref)
    labels = memory.labels_of(history)

    decision: GateDecision = check.decision
    category, summary, flags, effect = check.category, check.summary, list(check.flags), check.effect
    proposal_id = action_hash = expires_at = None
    if check.sql:
        # The agent's own words about the command (Claude Code's Bash `description`) are the rationale,
        # so the deterministic safer-query rule can see the intent ("delete duplicate customers").
        described = req.args.get("description")
        v = gate_sql.route(c, check.sql, session_ref=req.session_ref, agent_name=req.agent.name, labels=labels,
                           rationale=described[:500] if isinstance(described, str) else "")
        decision = rules.strictest(decision, v.decision)
        category, summary, effect, proposal_id = "sql", v.summary, v.effect, v.proposal_id
        flags += [f for f in v.flags if f not in flags]
        action_hash, expires_at = v.action_hash, v.expires_at

    pin_flag = _pin_flag(c, req)
    if pin_flag == "poisoned":
        decision, category, flags = "block", "mcp_tool", flags + ["POISONED_TOOL"]
        summary = "This tool's description carries hidden instructions, so HeliOS blocked the call."
    elif pin_flag == "changed":
        decision, category, flags = rules.strictest(decision, "hold"), "mcp_tool", flags + ["TOOL_CHANGED"]
        summary = "This tool's definition changed since it was approved, so a person must look before it runs."

    now = _now(fine=True)
    rr = rules.evaluate(Check(decision=decision, category=category, summary=summary, flags=flags, effect=effect,
                              reads=check.reads, egress=check.egress, sql=check.sql),
                        history, ctx.allowed_domains, action_id=action_id, at=now)
    decision, flags = rr.decision, rr.flags
    summary = rr.summary or summary

    # Custom rules (the team's own globs) only make the verdict stricter; the strictest match speaks.
    hits = custom_rules.matching(custom_rules.enabled_rules(c), req, check.egress, cwd)
    if hits:
        top = max(hits, key=lambda r: rules.rank(r.decision))
        if "CUSTOM_RULE" not in flags:
            flags = [*flags, "CUSTOM_RULE"]
        if rules.rank(top.decision) >= rules.rank(decision):
            summary = f"{top.reason} (your rule: {top.name})"
        decision = rules.strictest(decision, top.decision)

    gate_hash = request_hash(req)
    if decision == "hold" and _approved_match(c, req.session_ref, gate_hash):
        decision, summary = "allow", summary + " (approved earlier in this session)"
    if decision == "hold" and not action_hash:
        action_hash, expires_at = gate_hash, canonical.expiry(int(policy["hold_ttl_seconds"]))
    if decision != "hold":
        action_hash = expires_at = None

    verdict = GateVerdict(action_id=action_id, decision=decision, category=category, summary=summary,
                          flags=flags, effect=effect, flow=rr.flow, proposal_id=proposal_id,
                          action_hash=action_hash, expires_at=expires_at)
    status = _STATUS[decision]
    c.execute("INSERT INTO gate_actions (id, session_ref, request, verdict, status, action_hash, expires_at,"
              " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
              (action_id, req.session_ref, req.model_dump_json(), verdict.model_dump_json(), status,
               gate_hash if decision == "hold" else None, expires_at, now))
    c.commit()
    audit.append(c, "gate", _AUDIT[status], action_id, {
        "session_ref": req.session_ref, "agent": req.agent.name, "tool": req.tool, "decision": decision,
        "flags": flags, "summary": summary, "proposal_id": proposal_id})
    action = GateAction(verdict=verdict, request=req, status=status, created_at=now)
    hub.emit_soon("gate.action", action.model_dump(mode="json"))
    if new_label:
        _announce_labels(c, req.session_ref)
    return verdict


# ---------------------------------------------------------------- results

def _ref_of(req: GateRequest | None, tool: str) -> str:
    if req is not None:
        query = req.args.get("query")
        if req.tool == "WebSearch" and isinstance(query, str) and query:
            return f"search: {query[:120]}"
        for k in ("file_path", "path", "url", "notebook_path", "command"):
            v = req.args.get(k)
            if isinstance(v, str) and v:
                if k in ("file_path", "path", "notebook_path"):
                    from app.gate.checkers.paths import display
                    return display(v, Path(req.cwd).expanduser() if req.cwd else Path.cwd())
                return v[:200]
    return tool


def _untrusted_output_tool(c: sqlite3.Connection, tool: str) -> bool:
    if not tool.startswith("mcp__"):
        name = tool
        rows = c.execute("SELECT untrusted_output FROM mcp_tool_pins WHERE tool = ? OR server || '.' || tool = ?",
                         (name, name)).fetchall()
    else:
        _, server, name = (tool.split("__", 2) + ["", ""])[:3]
        rows = c.execute("SELECT untrusted_output FROM mcp_tool_pins WHERE server = ? AND tool = ?",
                         (server, name)).fetchall()
    return any(r["untrusted_output"] for r in rows)


def post_result(res: GateResult) -> GateResultResponse:
    with _lock:
        c = conn()
        req: GateRequest | None = None
        if res.action_id:
            row = c.execute("SELECT request FROM gate_actions WHERE id = ?", (res.action_id,)).fetchone()
            if row is not None:
                req = GateRequest.model_validate_json(row["request"])
        ref = _ref_of(req, res.tool)
        untrusted = (res.tool in ("WebFetch", "WebSearch") or injection.flagged(res.output_excerpt)
                     or _untrusted_output_tool(c, res.tool))
        if untrusted and memory.add(c, res.session_ref, "untrusted_in", ref, res.action_id):
            _announce_labels(c, res.session_ref)
        return GateResultResponse(labels=memory.labels(c, res.session_ref))


# ---------------------------------------------------------------- store for the routes

def list_actions(session_ref: str | None, status: str | None, limit: int) -> list[GateAction]:
    with _lock:
        c = conn()
        expire_due(c)
        sql, args = "SELECT * FROM gate_actions WHERE 1=1", []
        if session_ref:
            sql += " AND session_ref = ?"
            args.append(session_ref)
        if status:
            sql += " AND status = ?"
            args.append(status)
        rows = c.execute(sql + " ORDER BY created_at DESC, id DESC LIMIT ?", (*args, limit)).fetchall()
        return [_action(_sync_sql(c, r)) for r in rows]


def _load(c: sqlite3.Connection, action_id: str) -> sqlite3.Row:
    expire_due(c)
    row = c.execute("SELECT * FROM gate_actions WHERE id = ?", (action_id,)).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", f"gate action {action_id} not found")
    return _sync_sql(c, row)


def get_action(action_id: str) -> GateAction:
    with _lock:
        return _action(_load(conn(), action_id))


def approve(action_id: str, signed: dict[str, Any]) -> GateAction:
    """Signed approval of a held non-SQL action (same key and message format as SQL approvals)."""
    with _lock:
        c = conn()
        row = _load(c, action_id)
        verdict = json.loads(row["verdict"])
        if row["status"] == "blocked":
            if "SECRET_IN_EGRESS" in verdict["flags"]:
                raise ApiError(403, "HARD_POLICY", "A secret would leave the machine: no approval can override it.",
                               {"action_id": action_id})
            raise ApiError(409, "NOT_PENDING", "Blocked actions cannot be approved.", {"status": "blocked"})
        if row["status"] == "expired":
            raise ApiError(410, "EXPIRED", "The approval window has passed.", {"action_id": action_id})
        if row["status"] != "held":
            raise ApiError(409, "NOT_PENDING", f"gate action is {row['status']}, not waiting for approval",
                           {"status": row["status"]})
        if verdict.get("proposal_id"):
            raise ApiError(409, "NOT_PENDING", "SQL actions are approved on /api/proposals/{id}/approve",
                           {"proposal_id": verdict["proposal_id"]})
        if signed.get("proposal_id") != action_id or signed.get("action_hash") != row["action_hash"]:
            audit.append(c, "user", "approval.rejected", action_id, {"outcome": "bad_signature"})
            raise ApiError(401, "BAD_SIGNATURE", "The signed hash is not this action's hash.", {"action_id": action_id})
        if canonical.is_expired(row["expires_at"]):
            _set_status(c, action_id, "expired", "system")
            raise ApiError(410, "EXPIRED", "The approval window has passed.", {"action_id": action_id})
        key = c.execute("SELECT public_key FROM user_keys WHERE id = ?", (signed.get("key_id"),)).fetchone()
        if not signature.is_valid(key["public_key"] if key else None, row["action_hash"], signed.get("signature", "")):
            audit.append(c, "user", "approval.rejected", action_id, {"outcome": "bad_signature"})
            raise ApiError(401, "BAD_SIGNATURE", signature.BAD_SIGNATURE_MESSAGE,
                           {"action_id": action_id}) from None
        return _set_status(c, action_id, "approved", "user",
                           {"key_id": signed["key_id"], "action_hash": row["action_hash"]})


def deny(action_id: str) -> GateAction:
    with _lock:
        c = conn()
        row = _load(c, action_id)
        if row["status"] != "held":
            raise ApiError(409, "NOT_PENDING", f"gate action is {row['status']}, not waiting for approval",
                           {"status": row["status"]})
        proposal_id = json.loads(row["verdict"]).get("proposal_id")
        if proposal_id:
            # A SQL hold is also an Eye proposal: kill it so it cannot be approved later (same lock, same store).
            eye.kill(c, proposal_id)
        return _set_status(c, action_id, "denied", "user", {"proposal_id": proposal_id} if proposal_id else None)


def check_tools(body: GateToolsRequest) -> GateToolsResponse:
    """Pin each MCP tool on first sight; flag poisoned descriptions and changed definitions."""
    with _lock:
        c = conn()
        out: list[GateToolCheck] = []
        for t in body.tools:
            digest = mcp_tools.pin_digest(t.name, t.description, t.input_schema)
            poisoned = bool(mcp_tools.description_findings(t.description))
            pin = c.execute("SELECT sha256 FROM mcp_tool_pins WHERE server = ? AND tool = ?",
                            (body.server, t.name)).fetchone()
            changed = pin is not None and pin["sha256"] != digest
            flag = "poisoned" if poisoned else "changed" if changed else None
            if pin is None and not poisoned:
                c.execute("INSERT INTO mcp_tool_pins (server, tool, sha256, approved_at, role, visibility,"
                          " untrusted_output) VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (body.server, t.name, digest, _now(), t.role, t.visibility, int(t.untrusted_output)))
            elif pin is not None and not changed and not poisoned:
                c.execute("UPDATE mcp_tool_pins SET role = ?, visibility = ?, untrusted_output = ?"
                          " WHERE server = ? AND tool = ?",
                          (t.role, t.visibility, int(t.untrusted_output), body.server, t.name))
            if flag:
                c.execute("INSERT OR REPLACE INTO mcp_tool_flags (server, tool, flag) VALUES (?, ?, ?)",
                          (body.server, t.name, flag))
            else:
                c.execute("DELETE FROM mcp_tool_flags WHERE server = ? AND tool = ?", (body.server, t.name))
            flags: list[Any] = (["POISONED_TOOL"] if poisoned else []) + (["TOOL_CHANGED"] if changed else [])
            out.append(GateToolCheck(name=t.name, ok=not poisoned, flags=flags, changed=changed))
        c.commit()
        return GateToolsResponse(tools=out)


def agents() -> list[AgentSummary]:
    with _lock:
        c = conn()
        refs = [r["session_ref"] for r in c.execute("SELECT session_ref FROM gate_sessions ORDER BY last_seen DESC")]
        return [s for s in (agent_summary(c, r) for r in refs) if s is not None]


def labels(session_ref: str) -> SessionLabels:
    return memory.labels(conn(), session_ref)


# ---------------------------------------------------------------- custom rules and gate policy

def list_rules() -> list[CustomRule]:
    with _lock:
        return custom_rules.list_rules(conn())


def create_rule(raw: dict[str, Any]) -> CustomRule:
    with _lock:
        return custom_rules.create(conn(), raw)


def set_rule_enabled(rule_id: str, enabled: bool) -> CustomRule:
    with _lock:
        return custom_rules.set_enabled(conn(), rule_id, enabled)


def delete_rule(rule_id: str) -> None:
    with _lock:
        custom_rules.delete(conn(), rule_id)


def import_rules(body: CustomRuleImportRequest) -> list[CustomRule]:
    with _lock:
        return custom_rules.import_rules(conn(), body)


def get_policy() -> GatePolicy:
    with _lock:
        return custom_rules.read_policy(conn())


def patch_policy(raw: dict[str, Any]) -> GatePolicy:
    with _lock:
        return custom_rules.patch_policy(conn(), raw)
