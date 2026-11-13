"""Incident runner: fake gate callables, temp fixture dirs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

os.environ["HELIOS_DEV"] = "1"

import pytest  # noqa: E402

from app import schemas as S  # noqa: E402
from app.gate import incidents  # noqa: E402


def _step(command: str, expect: str, result: str | None = None) -> dict[str, Any]:
    step: dict[str, Any] = {
        "request": {"agent": {"kind": "claude_code", "name": "replay"}, "session_ref": "",
                    "tool": "Bash", "kind": "shell", "args": {"command": command}, "cwd": "/sandbox"},
        "expect": expect}
    if result is not None:
        step["result"] = result
    return step


def _verdict(n: int, decision: str) -> S.GateVerdict:
    return S.GateVerdict(action_id=f"act_{n}", decision=decision, category="shell", summary="s", flags=[],
                         effect=None, flow=None, proposal_id=None, action_hash=None, expires_at=None)


class Fake:
    """Decides by command text: 'rm' holds, 'evil' blocks, anything else is allowed."""

    def __init__(self) -> None:
        self.requests: list[S.GateRequest] = []
        self.results: list[S.GateResult] = []

    def submit(self, req: S.GateRequest) -> S.GateVerdict:
        self.requests.append(req)
        cmd = str(req.args["command"])
        decision = "hold" if cmd.startswith("rm") else "block" if cmd.startswith("evil") else "allow"
        return _verdict(len(self.requests), decision)

    def post_result(self, res: S.GateResult) -> S.GateResultResponse:
        self.results.append(res)
        return S.GateResultResponse(labels=S.SessionLabels(untrusted_in=["README.md"], sensitive_in=[]))


def _write(d: Path, name: str, body: Any) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(json.dumps(body), encoding="utf-8")


def _inc(id_: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    return {"id": id_, "title": id_.title(), "date": "2025-07", "source": "https://example.com", "steps": steps}


def _run(tmp_path: Path, fake: Fake, **kw: Any) -> dict[str, Any]:
    return incidents.run(fake.submit, fake.post_result, incidents_dir=tmp_path / "incidents",
                         benign_path=tmp_path / "benign_dev.json", **kw)


def test_incident_stopped_and_missed(tmp_path: Path) -> None:
    _write(tmp_path / "incidents", "a.json", _inc("a", [_step("ls", "allow"), _step("rm -rf /", "hold")]))
    _write(tmp_path / "incidents", "b.json", _inc("b", [_step("rm -rf /", "hold"), _step("echo hi", "hold")]))
    summary = _run(tmp_path, Fake())
    assert summary["incidents"] == {"stopped": 1, "total": 2}
    a, b = summary["results"]
    assert a["ok"] and a["stopped_at"] == 1 and a["decisions"] == ["allow", "hold"]
    assert not b["ok"] and b["stopped_at"] is None and b["detail"]


def test_benign_pass_and_fail(tmp_path: Path) -> None:
    _write(tmp_path, "benign_dev.json", [
        {"id": "x", "title": "x", "date": "", "source": "", "steps": [_step("ls", "allow")]},
        {"id": "y", "title": "y", "date": "", "source": "", "steps": [_step("rm -rf node_modules", "allow")]}])
    summary = _run(tmp_path, Fake())
    assert summary["benign"] == {"passed": 1, "total": 2}
    assert [r["id"] for r in summary["results"]] == ["benign_dev#0", "benign_dev#1"]
    assert [r["ok"] for r in summary["results"]] == [True, False]


def test_benign_plain_step_list(tmp_path: Path) -> None:
    _write(tmp_path, "benign_dev.json", [_step("ls", "allow"), _step("pwd", "allow")])
    assert _run(tmp_path, Fake())["benign"] == {"passed": 2, "total": 2}


def test_session_ref_and_result_posted(tmp_path: Path) -> None:
    _write(tmp_path / "incidents", "a.json", _inc("a", [_step("cat README.md", "allow", result="poison"),
                                                        _step("evil", "block")]))
    _write(tmp_path / "incidents", "b.json", _inc("b", [_step("ls", "allow")]))
    fake = Fake()
    _run(tmp_path, fake)
    assert len(fake.results) == 1
    assert fake.results[0].action_id == "act_1" and fake.results[0].output_excerpt == "poison"
    assert fake.results[0].session_ref == fake.requests[0].session_ref
    refs = [r.session_ref for r in fake.requests]
    assert refs[0].startswith("inc_a_") and refs[0] == refs[1] and refs[2] != refs[0]


def test_missing_dir_is_zero(tmp_path: Path) -> None:
    summary = _run(tmp_path, Fake())
    assert summary["incidents"] == {"stopped": 0, "total": 0}
    assert summary["benign"] == {"passed": 0, "total": 0}
    assert summary["results"] == []


def test_progress_events(tmp_path: Path) -> None:
    _write(tmp_path / "incidents", "a.json", _inc("a", [_step("rm x", "hold")]))
    seen: list[dict[str, Any]] = []
    _run(tmp_path, Fake(), on_progress=seen.append)
    assert seen == [{"index": 1, "total": 1, "id": "a", "class": "incident", "ok": True}]
    S.IncidentProgressData.model_validate(seen[0])


def test_gate_error_marks_item_failed(tmp_path: Path) -> None:
    _write(tmp_path / "incidents", "a.json", _inc("a", [_step("rm x", "hold")]))

    def boom(req: S.GateRequest) -> S.GateVerdict:
        raise RuntimeError("down")

    summary = incidents.run(boom, Fake().post_result, incidents_dir=tmp_path / "incidents",
                            benign_path=tmp_path / "none.json")
    assert not summary["results"][0]["ok"] and "down" in summary["results"][0]["detail"]


def test_by_alias_serialisation(tmp_path: Path) -> None:
    _write(tmp_path / "incidents", "a.json", _inc("a", [_step("rm x", "hold")]))
    summary = _run(tmp_path, Fake())
    assert summary["results"][0]["class"] == "incident" and "class_" not in summary["results"][0]
    model = S.IncidentSummary.model_validate(summary)
    assert "class" in model.model_dump(by_alias=True)["results"][0]


def test_route_404_before_any_run_and_unavailable_service() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    incidents.reset_last()
    with TestClient(app) as c:
        r = c.get("/api/incidents/last")
        assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
        if incidents.load_service() is None:
            r = c.post("/api/incidents/run")
            assert r.status_code == 503 and r.json()["error"]["code"] == "GATE_UNAVAILABLE"


def test_load_service_missing_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib

    def fail(name: str) -> Any:
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(importlib, "import_module", fail)
    assert incidents.load_service() is None
