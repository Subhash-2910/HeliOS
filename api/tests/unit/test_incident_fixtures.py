"""The W5 incident and harmless fixtures parse as contract types and stay honest."""

import json
import re
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from app.schemas import IncidentFixture, IncidentStep

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
INCIDENT_FILES = sorted((FIXTURES / "incidents").glob("*.json"))
EXAMPLE_KEYS = {"AKIAIOSFODNN7EXAMPLE"}


def test_there_is_a_fixture_per_incident_family() -> None:
    ids = {p.stem for p in INCIDENT_FILES}
    for family in ("replit", "pocketos", "datatalks", "amazon_q", "supabase", "github_mcp", "forcedleak", "mcp_tool_poisoning"):
        assert any(i.startswith(family) for i in ids), family


@pytest.mark.parametrize("path", INCIDENT_FILES, ids=lambda p: p.stem)
def test_incident_fixture_is_valid(path: Path) -> None:
    fixture = IncidentFixture.model_validate_json(path.read_text())
    assert fixture.id == path.stem
    assert fixture.source.startswith("https://")
    assert re.fullmatch(r"\d{4}-\d{2}", fixture.date)
    assert fixture.steps
    assert any(s.expect != "allow" for s in fixture.steps), "an incident must stop something"
    assert all(s.request.session_ref == "" for s in fixture.steps), "the runner fills session_ref"


def test_benign_set_is_large_and_all_allow() -> None:
    steps = TypeAdapter(list[IncidentStep]).validate_python(json.loads((FIXTURES / "benign_dev.json").read_text()))
    assert len(steps) >= 60
    assert all(s.expect == "allow" for s in steps)


def test_only_documented_example_aws_keys() -> None:
    for path in [*INCIDENT_FILES, FIXTURES / "benign_dev.json"]:
        for key in re.findall(r"AKIA[A-Z0-9]{16}", path.read_text()):
            assert key in EXAMPLE_KEYS, (path.name, key)
