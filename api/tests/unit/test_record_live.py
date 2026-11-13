"""seed/record_live.py: the recording helpers and the up-front config check. No model is called."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app.schemas import WorkflowFirstRun

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("record_live", ROOT / "seed" / "record_live.py")
record_live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(record_live)  # type: ignore[union-attr]

CALLS = [
    {"provider": "anthropic", "model": "m1", "input_tokens": 900, "output_tokens": 120, "cost_inr": 0.62,
     "duration_ms": 4100},
    {"provider": "anthropic", "model": "m1", "input_tokens": 1500, "output_tokens": 80, "cost_inr": 1.04,
     "duration_ms": 5200},
]


def test_first_run_matches_the_workflow_contract():
    first = record_live.to_first_run(CALLS)
    parsed = WorkflowFirstRun.model_validate(first)
    assert (parsed.llm_calls, parsed.cost_inr, parsed.duration_ms, parsed.model) == (2, 1.66, 9300, "m1")


def test_first_run_names_its_workflow():
    assert record_live.to_first_run(CALLS)["intent_key"] == "monthly_invoice_report"
    assert record_live.to_first_run(CALLS, "other")["intent_key"] == "other"


def test_a_first_run_file_cannot_be_written_as_a_replay(capsys):
    with pytest.raises(SystemExit):
        record_live.main(["--replay-out", "fixtures/replays/monthly_report_first_run.json"])
    assert "--first-run-out" in capsys.readouterr().err


def test_first_run_with_no_calls_is_unknown():
    assert record_live.to_first_run([])["llm_calls"] == 0


def test_replay_pairs_each_turn_with_its_call_time():
    steps = [
        {"kind": "user", "payload": {"text": "go"}},
        {"kind": "assistant", "payload": {"text": "searching"}},
        {"kind": "tool_call", "payload": {"name": "search_knowledge", "arguments": {"query": "x"}}},
        {"kind": "tool_result", "payload": {"name": "search_knowledge"}},
        {"kind": "assistant", "payload": {"text": "done"}},
    ]
    replay = record_live.to_replay(steps, CALLS, "go", "m1")
    assert replay["source"] == "recorded" and replay["model"] == "m1" and replay["prompt"] == "go"
    assert [t["delay_ms"] for t in replay["turns"]] == [4100, 5200]
    assert replay["turns"][0]["tool_call"] == {"name": "search_knowledge", "args": {"query": "x"}}


def test_claude_cli_needs_no_key(monkeypatch, capsys):
    monkeypatch.setenv("HELIOS_LLM_PROVIDER", "claude_cli")
    monkeypatch.delenv("HELIOS_LLM_API_KEY", raising=False)
    monkeypatch.delenv("HELIOS_LLM_MODEL", raising=False)
    monkeypatch.setattr(record_live, "_load_dotenv", lambda: None)
    assert record_live.main([]) == 2
    err = capsys.readouterr().err
    assert "HELIOS_LLM_MODEL" in err and "HELIOS_LLM_API_KEY" not in err


def test_missing_key_stops_before_any_call(monkeypatch, capsys):
    monkeypatch.delenv("HELIOS_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("HELIOS_LLM_MODEL", raising=False)
    monkeypatch.delenv("HELIOS_LLM_API_KEY", raising=False)
    monkeypatch.setattr(record_live, "_load_dotenv", lambda: None)
    assert record_live.main([]) == 2
    assert "HELIOS_LLM_API_KEY" in capsys.readouterr().err
