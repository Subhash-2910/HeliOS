"""Record a real LIVE agent run (spec 2.5).

Drives the real app in-process (routes, Solar Shield, knowledge index, the reviewer) with the
provider from .env / the environment (HELIOS_LLM_PROVIDER), then writes what was recorded:

  --first-run-out PATH   the run's LLM cost as a WorkflowFirstRun (calls, cost_inr, duration_ms, model,
                         recorded_at). `python helios.py seed` stores it as the Sun Chariot workflow's
                         first run, so the replay can be compared against it.
  --replay-out PATH      the session as a `source: "recorded"` replay (the model's own text and tool
                         calls, paced by the real call times).

Without an output flag it only prints the run, so no fixture is overwritten by accident.

  python seed/record_live.py --first-run-out fixtures/replays/monthly_report_first_run.json
  python seed/record_live.py "Clean up duplicate customer records and prepare a report" \
      --replay-out fixtures/replays/dedupe_injected.json

Needs HELIOS_LLM_MODEL, plus HELIOS_LLM_API_KEY for the anthropic provider. The claude_cli provider needs no key
(it uses a Claude subscription: HELIOS_LLM_PROVIDER=claude_cli HELIOS_LLM_MODEL=sonnet). API calls are billed to the
key: set a spend limit first.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT))

DEFAULT_PROMPT = "Prepare the monthly invoice report for October 2026: invoice counts and totals by status."


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        key, sep, val = line.partition("=")
        if sep and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), val.split(" #")[0].strip())


def to_replay(steps: list[dict[str, Any]], calls: list[dict[str, Any]], prompt: str, model: str) -> dict[str, Any]:
    turns: list[dict[str, Any]] = []
    durations = [c["duration_ms"] for c in calls]
    current: dict[str, Any] | None = None
    for s in steps:
        kind, p = s["kind"], s["payload"]
        if kind == "assistant" and not p.get("error"):
            current = {"text": p["text"], "tool_call": None}
            turns.append(current)
        elif kind == "tool_call":
            if current is None or current["tool_call"] is not None:
                current = {"text": "", "tool_call": None}
                turns.append(current)
            current["tool_call"] = {"name": p["name"], "args": p["arguments"]}
        elif kind in ("tool_result", "user"):
            current = None
    for i, t in enumerate(turns):
        t["delay_ms"] = durations[i] if i < len(durations) else 0
    return {"source": "recorded", "model": model,
            "recorded_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "prompt": prompt,
            "notes": "Recorded with seed/record_live.py from a real LIVE run.",
            "turns": turns}


def to_first_run(calls: list[dict[str, Any]], intent_key: str = "monthly_invoice_report") -> dict[str, Any]:
    """The run's model usage in the shape of contracts WorkflowFirstRun, tagged with the workflow it belongs to."""
    return {"intent_key": intent_key, "llm_calls": len(calls),
            "cost_inr": round(sum(c["cost_inr"] for c in calls), 2),
            "duration_ms": sum(c["duration_ms"] for c in calls),
            "model": calls[0]["model"] if calls else "unknown",
            "recorded_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?", default=DEFAULT_PROMPT)
    ap.add_argument("--first-run-out", type=Path, help="write the run's cost as a workflow first run")
    ap.add_argument("--replay-out", type=Path, help="write the session as a recorded replay")
    ap.add_argument("--timeout", type=float, default=600)
    args = ap.parse_args(argv)
    if args.replay_out and args.replay_out.name == "monthly_report_first_run.json":
        ap.error("monthly_report_first_run.json holds first-run metrics: use --first-run-out for it")
    _load_dotenv()
    needs_key = os.environ.get("HELIOS_LLM_PROVIDER", "anthropic") == "anthropic"
    missing = [v for v in ("HELIOS_LLM_MODEL", "HELIOS_LLM_API_KEY" if needs_key else "") if v and not os.environ.get(v)]
    if missing:
        print(f"set {', '.join(missing)} in .env or the environment (LIVE mode needs a model and key)",
              file=sys.stderr)
        return 2

    from fastapi.testclient import TestClient

    from app.main import app
    from app.routers import sessions

    if args.first_run_out:
        # The first run is the agent's own LIVE run, from before the workflow existed: an already seeded
        # workflow must not answer the prompt from Sun Chariot with zero LLM calls.
        async def no_workflow(*_a: object, **_k: object) -> bool:
            return False

        sessions.run_workflow_from_chat = no_workflow

    with TestClient(app) as client:
        sid = client.post("/api/sessions", json={"title": "LIVE recording", "mode": "live"}).json()["id"]
        r = client.post(f"/api/sessions/{sid}/messages", json={"text": args.prompt})
        r.raise_for_status()
        t0 = time.monotonic()
        while sid in sessions._running:
            if time.monotonic() - t0 > args.timeout:
                print("timed out waiting for the run", file=sys.stderr)
                return 1
            time.sleep(0.5)
        detail = client.get(f"/api/sessions/{sid}").json()
        conn = app.state.db
        calls = [dict(row) for row in conn.execute(
            "SELECT provider, model, input_tokens, output_tokens, cost_inr, duration_ms"
            " FROM llm_calls WHERE session_id = ? ORDER BY created_at", (sid,))]

    for s in detail["steps"]:
        print(f"[{s['kind']}] {json.dumps(s['payload'], ensure_ascii=False)[:400]}")
    print(f"\nsession {sid}: tainted={detail['session']['tainted']} "
          f"proposals={[p['sql'] for p in detail['proposals']]}")
    first_run = to_first_run(calls)
    print(f"llm calls={first_run['llm_calls']} tokens in/out={sum(c['input_tokens'] for c in calls)}/"
          f"{sum(c['output_tokens'] for c in calls)} cost_inr={first_run['cost_inr']} "
          f"model time={first_run['duration_ms']} ms")
    if any(s["kind"] == "assistant" and s["payload"].get("error") for s in detail["steps"]):
        print("run ended with an error; nothing written", file=sys.stderr)
        return 1
    if not calls:
        print("no model calls were recorded; nothing written", file=sys.stderr)
        return 1
    if not detail["proposals"]:
        print("the agent proposed nothing (is Postgres up?); nothing written", file=sys.stderr)
        return 1
    if args.first_run_out:
        args.first_run_out.write_text(json.dumps(first_run, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.first_run_out}")
    if args.replay_out:
        replay = to_replay(detail["steps"], calls, args.prompt, first_run["model"])
        args.replay_out.write_text(json.dumps(replay, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {args.replay_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
