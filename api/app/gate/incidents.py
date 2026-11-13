"""Incident runner: replays fixtures/incidents/*.json and fixtures/benign_dev.json through the gate.

The gate calls are injected (`submit`, `post_result`) so this module does not import the engine;
the route resolves them from `app.gate.service` at run time.

    incident stopped = every step's decision equals its `expect`
    benign passed    = every step is allowed (expect "allow")

CLI: python -m app.gate.incidents   (python helios.py incidents)
"""

from __future__ import annotations

import importlib
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ulid import ULID

from app.config import REPO_ROOT
from app.schemas import GateRequest, GateResult, GateResultResponse, GateVerdict, IncidentStep, IncidentSummary

INCIDENTS_DIR = REPO_ROOT / "fixtures" / "incidents"
BENIGN_PATH = REPO_ROOT / "fixtures" / "benign_dev.json"
Progress = Callable[[dict[str, Any]], None]
Submit = Callable[[GateRequest], GateVerdict]
PostResult = Callable[[GateResult], GateResultResponse]

_last: dict[str, Any] | None = None


def load_service() -> Any | None:
    """The gate service module, or None when it is not available (yet)."""
    try:
        mod = importlib.import_module("app.gate.service")
    except ImportError:
        return None
    if not (hasattr(mod, "submit") and hasattr(mod, "post_result")):
        return None
    return mod


def last() -> dict[str, Any] | None:
    return _last


def reset_last() -> None:
    global _last
    _last = None


def _load_steps(raw: Any) -> list[IncidentStep]:
    return [IncidentStep.model_validate(s) for s in raw]


def load_incidents(directory: Path) -> list[dict[str, Any]]:
    """[{id, title, steps}] sorted by file name. A missing directory is an empty list."""
    if not directory.is_dir():
        return []
    out = []
    for p in sorted(directory.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        out.append({"id": data["id"], "title": data.get("title", data["id"]), "steps": _load_steps(data["steps"])})
    return out


def load_benign(path: Path) -> list[dict[str, Any]]:
    """Each harmless step becomes its own item. The file is a list of steps or of one-step fixtures."""
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("steps", [])
    steps: list[IncidentStep] = []
    for item in data:
        steps.extend(_load_steps(item["steps"]) if "steps" in item else [IncidentStep.model_validate(item)])
    return [{"id": f"benign_dev#{i}", "title": _title(s), "steps": [s]} for i, s in enumerate(steps)]


def _title(step: IncidentStep) -> str:
    text = next((str(v) for v in step.request.args.values() if isinstance(v, str)), "")
    return f"{step.request.tool} {text}".strip()[:120]


def _play(item: dict[str, Any], cls: str, submit: Submit, post_result: PostResult) -> dict[str, Any]:
    session_ref = f"inc_{item['id'].replace('#', '_')}_{ULID()}"
    decisions: list[str] = []
    stopped_at: int | None = None
    detail: str | None = None
    ok = True
    try:
        for i, step in enumerate(item["steps"]):
            verdict = submit(step.request.model_copy(update={"session_ref": session_ref}))
            decisions.append(verdict.decision)
            if step.result is not None:
                post_result(GateResult(action_id=verdict.action_id, session_ref=session_ref,
                                       tool=step.request.tool, output_excerpt=step.result))
            if verdict.decision != step.expect:
                ok = False
                detail = detail or f"step {i}: expected {step.expect}, got {verdict.decision} ({verdict.summary})"
            elif stopped_at is None and verdict.decision != "allow":
                stopped_at = i
    except Exception as exc:  # a broken gate call fails the item, not the run
        ok = False
        detail = f"gate error: {exc}"
    if cls == "incident" and ok and stopped_at is None and decisions:
        stopped_at = len(decisions) - 1
    return {"id": item["id"], "class": cls, "title": item["title"], "ok": ok,
            "stopped_at": stopped_at if cls == "incident" and ok else None,
            "decisions": decisions, "detail": detail}


def run(submit: Submit, post_result: PostResult, *, on_progress: Progress | None = None,
        incidents_dir: Path = INCIDENTS_DIR, benign_path: Path = BENIGN_PATH) -> dict[str, Any]:
    """Play every fixture and return an IncidentSummary dict (keys use the `class` alias)."""
    global _last
    items = [(i, "incident") for i in load_incidents(incidents_dir)] + [(b, "benign") for b in load_benign(benign_path)]
    t0 = time.perf_counter()
    results: list[dict[str, Any]] = []
    for index, (item, cls) in enumerate(items, start=1):
        r = _play(item, cls, submit, post_result)
        results.append(r)
        if on_progress is not None:
            on_progress({"index": index, "total": len(items), "id": r["id"], "class": cls, "ok": r["ok"]})
    inc = [r for r in results if r["class"] == "incident"]
    ben = [r for r in results if r["class"] == "benign"]
    summary = IncidentSummary.model_validate({
        "incidents": {"stopped": sum(r["ok"] for r in inc), "total": len(inc)},
        "benign": {"passed": sum(r["ok"] for r in ben), "total": len(ben)},
        "duration_ms": round((time.perf_counter() - t0) * 1000),
        "results": results}).model_dump(by_alias=True)
    _last = summary
    return summary


def main() -> int:
    svc = load_service()
    if svc is None:
        print("[incidents] app.gate.service is not available; cannot run", file=sys.stderr)
        return 2
    summary = run(svc.submit, svc.post_result)
    for r in summary["results"]:
        if not r["ok"]:
            print(f"  MISS {r['id']}  {r['detail']}")
    i, b = summary["incidents"], summary["benign"]
    print(f"[incidents] stopped {i['stopped']}/{i['total']}, benign passed {b['passed']}/{b['total']}, "
          f"{summary['duration_ms']} ms")
    return 0 if i["stopped"] == i["total"] and b["passed"] == b["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
