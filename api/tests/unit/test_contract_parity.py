"""contracts/schemas.ts and contracts/schemas.py must describe the same wire shapes.

Parses the TypeScript source (interfaces and string-literal unions) with a small brace-depth
scanner and compares it with the pydantic models: same field names, same optional fields,
same literal values.
"""

from __future__ import annotations

import re
import typing
from pathlib import Path

import pytest
from pydantic import BaseModel

import app.schemas as py

TS_PATH = Path(__file__).resolve().parents[3] / "contracts" / "schemas.ts"

# Python-only helper models and names that differ on purpose (documented in contracts/api.md).
_PY_RENAMES = {"class_": "class"}


def _strip_comments(src: str) -> str:
    """One pass, left to right, so `/*` inside a line comment or a string is not a comment."""
    token = re.compile(r'"(?:[^"\\\n]|\\.)*"|//[^\n]*|/\*.*?\*/', re.S)
    return token.sub(lambda m: m.group(0) if m.group(0).startswith('"') else "", src)


def _ts_interfaces(src: str) -> dict[str, dict[str, bool]]:
    """name -> {field: optional} for every `export interface` (top-level fields only)."""
    out: dict[str, dict[str, bool]] = {}
    for m in re.finditer(r"export interface (\w+)(?:<[^>{]*>)?(?:\s+extends\s+[^{]+)?\s*\{", src):
        depth, i, start = 1, m.end(), m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(src[i], 0)
            i += 1
        body, fields, level = src[start : i - 1], {}, 0
        for line in body.splitlines():
            if level == 0:
                fm = re.match(r"\s*(\w+)(\?)?\s*:", line)
                if fm:
                    fields[fm.group(1)] = fm.group(2) == "?"
            level += line.count("{") - line.count("}")
        out[m.group(1)] = fields
    return out


def _ts_string_unions(src: str) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for m in re.finditer(r"export type (\w+)\s*=\s*([^;]+);", src):
        parts = [p.strip() for p in m.group(2).split("|") if p.strip()]
        if parts and all(re.fullmatch(r'"[^"]*"', p) for p in parts):
            out[m.group(1)] = {p.strip('"') for p in parts}
    return out


SRC = _strip_comments(TS_PATH.read_text(encoding="utf-8"))
TS_INTERFACES = _ts_interfaces(SRC)
TS_UNIONS = _ts_string_unions(SRC)

GATE_INTERFACES = [
    "GateAgent", "GateRequest", "GateVerdict", "ActionEffect", "FlowTrace", "FlowStep", "GateResult",
    "SessionLabels", "GateResultResponse", "AgentSummary", "AgentListResponse", "GateAction",
    "GateActionListResponse", "McpToolSpec", "GateToolsRequest", "GateToolCheck", "GateToolsResponse",
    "IncidentStep", "IncidentFixture", "IncidentResult", "IncidentSummary", "IncidentProgressData",
]
GATE_UNIONS = [
    "ActionKind", "GateDecision", "AgentKind", "GateCategory", "GateActionStatus", "GateIndicator",
    "FlowStepKind", "McpToolRole", "McpToolVisibility", "IncidentClass",
]


def _py_fields(model: type[BaseModel]) -> dict[str, bool]:
    return {(f.alias or _PY_RENAMES.get(n, n)): not f.is_required() for n, f in model.model_fields.items()}


def _shared_models() -> list[str]:
    return sorted(n for n in TS_INTERFACES
                  if isinstance(getattr(py, n, None), type) and issubclass(getattr(py, n), BaseModel))


def test_parser_sees_the_gate_types() -> None:
    missing = [n for n in GATE_INTERFACES if n not in TS_INTERFACES]
    missing += [n for n in GATE_UNIONS if n not in TS_UNIONS]
    assert not missing, f"not in schemas.ts: {missing}"


@pytest.mark.parametrize("name", GATE_INTERFACES)
def test_gate_interface_has_a_python_mirror(name: str) -> None:
    model = getattr(py, name, None)
    assert isinstance(model, type) and issubclass(model, BaseModel), f"{name} missing in schemas.py"


@pytest.mark.parametrize("name", _shared_models())
def test_field_names_match(name: str) -> None:
    assert set(_py_fields(getattr(py, name))) == set(TS_INTERFACES[name]), name


@pytest.mark.parametrize("name", GATE_INTERFACES)
def test_gate_optional_fields_match(name: str) -> None:
    """TS `field?:` <=> the Python field has a default."""
    assert _py_fields(getattr(py, name)) == TS_INTERFACES[name], name


@pytest.mark.parametrize("name", sorted(n for n in TS_UNIONS if hasattr(py, n)))
def test_literal_values_match(name: str) -> None:
    assert set(typing.get_args(getattr(py, name))) == TS_UNIONS[name], name


@pytest.mark.parametrize("name", GATE_UNIONS)
def test_gate_union_has_a_python_mirror(name: str) -> None:
    assert hasattr(py, name), f"{name} missing in schemas.py"


def test_gate_indicator_list() -> None:
    assert TS_UNIONS["GateIndicator"] == {
        "MASS_DELETE", "PROTECTED_PATH", "OUTSIDE_PROJECT", "DESTRUCTIVE_INFRA", "HISTORY_REWRITE",
        "REMOTE_CODE", "TOO_COMPLEX", "SECRET_IN_EGRESS", "PII_IN_EGRESS", "UNKNOWN_DOMAIN",
        "DATA_IN_URL", "LEAK_CHAIN", "POISONED_TOOL", "TOOL_CHANGED", "SENSITIVE_READ", "UNTRUSTED_READ",
        "CUSTOM_RULE", "HELIOS_SELF",
    }
