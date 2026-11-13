"""Custom rules and the editable gate policy (contracts/api.md, "Gate": /api/gate/rules*, /api/gate/policy).

A custom rule is a fixed glob pattern a team adds through a form or a JSON/YAML file. It can only
make a verdict stricter (hold or block); the engine combines it by "strictest wins". Matching is a
pure function: Python `fnmatch`, case-sensitive for commands and paths, case-insensitive for
domains and tools. No LLM, no I/O besides the app store.
"""

from __future__ import annotations

import fnmatch
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError
from ulid import ULID

from app import audit
from app.errors import ApiError
from app.gate.checkers import paths, shell
from app.gate.checkers.base import GATE_POLICY_DEFAULTS, Egress
from app.gate.rules import host_of
from app.schemas import (
    CustomRule, CustomRuleImportRequest, CustomRuleSpec, GatePolicy, GatePolicyPatch, GateRequest,
)

NAME_MAX, PATTERN_MAX, REASON_MAX = 80, 300, 300
_PATH_KEYS = ("file_path", "path", "notebook_path")
_LIST_KEYS = ("protected_paths", "sensitive_paths", "allowed_domains")
_INT_RANGES = {"mass_delete_files": (1, 100000), "hold_ttl_seconds": (30, 3600)}


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- validation

def spec_problems(raw: Any) -> list[tuple[str, str]]:
    """[(field, message), ...] for one rules-file entry or form body; empty when it is a valid spec."""
    if not isinstance(raw, dict):
        return [("rule", "each rule must be an object")]
    try:
        spec = CustomRuleSpec.model_validate(raw)
    except ValidationError as e:
        return [(str(err["loc"][0]) if err["loc"] else "rule", err["msg"]) for err in e.errors()]
    out: list[tuple[str, str]] = []
    if not spec.name.strip() or len(spec.name) > NAME_MAX:
        out.append(("name", f"name must be 1 to {NAME_MAX} characters"))
    if not spec.pattern.strip() or len(spec.pattern) > PATTERN_MAX:
        out.append(("pattern", f"pattern must be non-empty and at most {PATTERN_MAX} characters"))
    if not spec.reason.strip() or len(spec.reason) > REASON_MAX:
        out.append(("reason", f"reason must be non-empty and at most {REASON_MAX} characters"))
    return out


def _validated(raw: Any) -> CustomRuleSpec:
    problems = spec_problems(raw)
    if problems:
        field, message = problems[0]
        raise ApiError(422, "VALIDATION", message, {"field": field})
    return CustomRuleSpec.model_validate(raw)


# ---------------------------------------------------------------- store

def _rule(row: sqlite3.Row) -> CustomRule:
    return CustomRule(id=row["id"], name=row["name"], target=row["target"], pattern=row["pattern"],
                      decision=row["decision"], reason=row["reason"], enabled=bool(row["enabled"]),
                      source=row["source"], created_at=row["created_at"])


def _insert(c: sqlite3.Connection, spec: CustomRuleSpec, source: str, created_at: str) -> CustomRule:
    rule = CustomRule(**spec.model_dump(), id=f"rule_{ULID()}", source=source,  # type: ignore[arg-type]
                      created_at=created_at)
    c.execute("INSERT INTO gate_rules (id, name, target, pattern, decision, reason, enabled, source, created_at)"
              " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
              (rule.id, rule.name, rule.target, rule.pattern, rule.decision, rule.reason, int(rule.enabled),
               rule.source, rule.created_at))
    return rule


def _audit_rule(c: sqlite3.Connection, event: str, rule: CustomRule) -> None:
    audit.append(c, "user", event, rule.id, {"name": rule.name, "target": rule.target, "pattern": rule.pattern,
                                             "decision": rule.decision, "enabled": rule.enabled,
                                             "source": rule.source})


def list_rules(c: sqlite3.Connection) -> list[CustomRule]:
    return [_rule(r) for r in c.execute("SELECT * FROM gate_rules ORDER BY created_at, rowid")]


def enabled_rules(c: sqlite3.Connection) -> list[CustomRule]:
    return [_rule(r) for r in c.execute("SELECT * FROM gate_rules WHERE enabled = 1 ORDER BY created_at, rowid")]


def create(c: sqlite3.Connection, raw: Any) -> CustomRule:
    rule = _insert(c, _validated(raw), "form", _now())
    c.commit()
    _audit_rule(c, "rule.created", rule)
    return rule


def _get(c: sqlite3.Connection, rule_id: str) -> CustomRule:
    row = c.execute("SELECT * FROM gate_rules WHERE id = ?", (rule_id,)).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", f"rule {rule_id} not found")
    return _rule(row)


def set_enabled(c: sqlite3.Connection, rule_id: str, enabled: bool) -> CustomRule:
    _get(c, rule_id)
    c.execute("UPDATE gate_rules SET enabled = ? WHERE id = ?", (int(enabled), rule_id))
    c.commit()
    rule = _get(c, rule_id)
    _audit_rule(c, "rule.updated", rule)
    return rule


def delete(c: sqlite3.Connection, rule_id: str) -> None:
    rule = _get(c, rule_id)
    c.execute("DELETE FROM gate_rules WHERE id = ?", (rule_id,))
    c.commit()
    _audit_rule(c, "rule.deleted", rule)


def _parse_file(body: CustomRuleImportRequest) -> list[Any]:
    try:
        data = json.loads(body.content) if body.format == "json" else yaml.safe_load(body.content)
    except (ValueError, yaml.YAMLError) as e:
        raise ApiError(422, "VALIDATION", f"the file is not valid {body.format.upper()}",
                       {"field": "content", "errors": [{"index": None, "field": "content",
                                                        "message": str(e).splitlines()[0][:200]}]}) from None
    if isinstance(data, dict) and isinstance(data.get("rules"), list):
        return list(data["rules"])
    if isinstance(data, list):
        return data
    raise ApiError(422, "VALIDATION", 'a rules file is a list of rules or an object {"rules": [...]}',
                   {"field": "content", "errors": [{"index": None, "field": "content",
                                                    "message": "expected a list or {rules: [...]}"}]})


def import_rules(c: sqlite3.Connection, body: CustomRuleImportRequest) -> list[CustomRule]:
    """All or nothing: every entry is checked before anything is written."""
    entries = _parse_file(body)
    errors = [{"index": i, "field": f, "message": m} for i, raw in enumerate(entries) for f, m in spec_problems(raw)]
    if errors:
        raise ApiError(422, "VALIDATION", f"{len({e['index'] for e in errors})} rule(s) in the file are not valid;"
                       " nothing was imported", {"errors": errors})
    specs = [CustomRuleSpec.model_validate(raw) for raw in entries]
    removed: list[CustomRule] = []
    now = _now()
    try:
        if body.replace:
            removed = [_rule(r) for r in c.execute("SELECT * FROM gate_rules WHERE source = 'file'")]
            c.execute("DELETE FROM gate_rules WHERE source = 'file'")
        imported = [_insert(c, s, "file", now) for s in specs]
        c.commit()
    except Exception:
        c.rollback()
        raise
    for rule in removed:
        _audit_rule(c, "rule.deleted", rule)
    for rule in imported:
        _audit_rule(c, "rule.created", rule)
    return imported


# ---------------------------------------------------------------- matching (pure)

def simple_commands(command: str) -> list[str]:
    """Each simple command in a shell line, as words joined by spaces (substitutions included).
    Anything the shell reader cannot split yields no simple commands; the whole line still matches."""
    out: list[str] = []

    def walk(text: str, depth: int) -> None:
        try:
            prep = shell.prepare(text)
            lines = shell.pipelines(shell.tokens(prep.text))
        except (shell.Unreadable, ValueError):
            return
        for pipeline in lines:
            out.extend(" ".join(stage.words) for stage in pipeline if stage.words)
        if depth < 3:
            for inner in [*prep.substs, *prep.procsubs]:
                walk(inner, depth + 1)

    walk(command, 0)
    return out


def _command(req: GateRequest) -> str:
    for k in ("command", "cmd", "script"):
        v = req.args.get(k)
        if isinstance(v, str) and v.strip():
            return v
    return ""


def _host(req: GateRequest, egress: Egress | None) -> str:
    if egress is not None and egress.destination:
        return host_of(egress.destination)
    v = req.args.get("url")
    return host_of(v) if isinstance(v, str) and v else ""


def matches(rule: CustomRule, req: GateRequest, egress: Egress | None, cwd: Path) -> bool:
    if not rule.enabled:
        return False
    if rule.target == "tool":
        return fnmatch.fnmatchcase(req.tool.lower(), rule.pattern.lower())
    if rule.target == "domain":
        host = _host(req, egress)
        return bool(host) and fnmatch.fnmatchcase(host.lower(), rule.pattern.lower())
    if rule.target == "command":
        command = _command(req)
        if not command:
            return False
        candidates = [command.strip(), *simple_commands(command)]
        return any(fnmatch.fnmatchcase(c, rule.pattern) for c in candidates)
    # path
    for k in _PATH_KEYS:
        v = req.args.get(k)
        if isinstance(v, str) and v:
            absolute = Path(os.path.normpath(paths.resolve(v, cwd))).as_posix()
            if any(fnmatch.fnmatchcase(p, rule.pattern) for p in (paths.display(v, cwd), absolute)):
                return True
    return False


def matching(rules: list[CustomRule], req: GateRequest, egress: Egress | None, cwd: Path) -> list[CustomRule]:
    return [r for r in rules if matches(r, req, egress, cwd)]


# ---------------------------------------------------------------- gate policy

def read_policy(c: sqlite3.Connection) -> GatePolicy:
    keys = tuple(GATE_POLICY_DEFAULTS)
    stored = {r["key"]: json.loads(r["value"]) for r in c.execute(
        f"SELECT key, value FROM policy WHERE key IN ({','.join('?' * len(keys))})", keys)}
    return GatePolicy(**{k: stored.get(k, v) for k, v in GATE_POLICY_DEFAULTS.items()})


def _check_patch(raw: dict[str, Any]) -> GatePolicyPatch:
    for key, value in raw.items():
        if key in _LIST_KEYS:
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ApiError(422, "VALIDATION", f"{key} must be a list of strings", {"field": key})
            if any(not v.strip() for v in value):
                raise ApiError(422, "VALIDATION", f"{key} cannot hold an empty entry", {"field": key})
            if len(set(value)) != len(value):
                raise ApiError(422, "VALIDATION", f"{key} has a duplicate entry", {"field": key})
        elif key in _INT_RANGES:
            lo, hi = _INT_RANGES[key]
            if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
                raise ApiError(422, "VALIDATION", f"{key} must be a whole number from {lo} to {hi}", {"field": key})
        else:
            raise ApiError(422, "VALIDATION", f"{key} is not a gate policy key", {"field": key})
    return GatePolicyPatch.model_validate(raw)


def patch_policy(c: sqlite3.Connection, raw: dict[str, Any]) -> GatePolicy:
    patch = _check_patch(raw)
    changes = patch.model_dump(exclude_unset=True)
    before = read_policy(c).model_dump()
    changed = [k for k, v in changes.items() if before[k] != v]
    for key in changed:
        c.execute("INSERT INTO policy (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                  (key, json.dumps(changes[key])))
    c.commit()
    if changed:
        audit.append(c, "user", "gate.policy_changed", None,
                     {"keys": changed, "values": {k: changes[k] for k in changed}})
    return read_policy(c)
