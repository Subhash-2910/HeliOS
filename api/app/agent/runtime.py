"""Bounded tool loop (spec 5.3).

    for step in 1..8:
      turn = replay.next() if mode != live else provider.complete(redacted(messages), tools)
      record + emit session.step
      no tool call -> stop
      result = tools.dispatch(...)            # always live, in every mode
      untrusted hits -> taint the session, wrap the text in <untrusted_content>
      propose_* -> proposal.tainted = session.tainted; stop unless decision == auto
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.agent import replay as replay_mod
from app.agent.prompts import MAX_STEPS
from app.agent.providers import Provider, ProviderError
from app.agent.replay import Replay, Turn
from app.agent.taint import is_tainted, now_iso, raise_taint, source_ref_for, wrap_untrusted
from app.agent.tools import TOOL_SCHEMAS, ToolDeps, ToolError, dispatch
from app.shield import Shield

Emit = Callable[[str, dict[str, Any], str | None], Awaitable[None]]


@dataclass
class RunResult:
    steps: int
    stopped: str                              # done | proposal | step_limit | no_replay | provider_error
    proposals: list[dict[str, Any]] = field(default_factory=list)


def _replay_speed() -> float:
    """1.0 = recorded pacing. Tests set HELIOS_REPLAY_SPEED=0 to skip delays."""
    try:
        return float(os.environ.get("HELIOS_REPLAY_SPEED", "1"))
    except ValueError:
        return 1.0


class AgentRuntime:
    def __init__(self, conn: sqlite3.Connection, deps: ToolDeps, emit: Emit, *,
                 provider_factory: Callable[[], Provider] | None = None,
                 replay_dir: Path = replay_mod.REPLAY_DIR) -> None:
        self.conn, self.deps, self.emit = conn, deps, emit
        self.provider_factory = provider_factory
        self.replay_dir = replay_dir

    # ------------------------------------------------------------ persistence

    def _record(self, session_id: str, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        (ord_,) = self.conn.execute("SELECT coalesce(max(ord), 0) + 1 FROM session_steps"
                                    " WHERE session_id = ?", (session_id,)).fetchone()
        self.conn.execute("INSERT INTO session_steps (session_id, ord, kind, payload, created_at)"
                          " VALUES (?, ?, ?, ?, ?)",
                          (session_id, ord_, kind, json.dumps(payload, ensure_ascii=False), now_iso()))
        self.conn.commit()
        return {"ord": ord_, "kind": kind, "payload": payload}

    async def _step(self, session_id: str, kind: str, payload: dict[str, Any]) -> None:
        await self.emit("session.step", self._record(session_id, kind, payload), session_id)

    async def step(self, session_id: str, kind: str, payload: dict[str, Any]) -> None:
        """Record and broadcast one session step (used by the Sun Chariot chat shortcut)."""
        await self._step(session_id, kind, payload)

    # ------------------------------------------------------------ run

    async def run(self, session_id: str, prompt: str, mode: str) -> RunResult:
        await self._step(session_id, "user", {"text": prompt})
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]

        replay: Replay | None = None
        provider: Provider | None = None
        if mode == "live":
            try:
                if self.provider_factory is None:
                    raise ProviderError("LIVE mode is not configured")
                provider = self.provider_factory()
            except ProviderError as e:
                await self._step(session_id, "assistant", {"text": f"LIVE unavailable: {e}. "
                                                           "Switch the session to REPLAY.", "error": True})
                return RunResult(0, "provider_error")
        else:
            replay = replay_mod.find_for_prompt(prompt, TOOL_SCHEMAS, self.replay_dir)
            if replay is None:
                await self._step(session_id, "assistant", {
                    "text": "No recording exists for this prompt. Use a suggestion chip, or switch "
                            "the session to LIVE.", "error": True})
                return RunResult(0, "no_replay")
            # The chip must say what this is: a recorded run (REPLAY) or hand-written (SIMULATED).
            self.conn.execute("UPDATE sessions SET mode = ? WHERE id = ?", (replay.session_mode, session_id))
            self.conn.commit()

        proposals: list[dict[str, Any]] = []
        tainted_refs: set[str] = set()
        speed = _replay_speed()
        for step in range(1, MAX_STEPS + 1):
            if replay is not None:
                turn = replay.next()
                if turn is None:
                    return RunResult(step - 1, "done", proposals)
                if turn.delay_ms and speed > 0:
                    await asyncio.sleep(turn.delay_ms / 1000 / speed)
            else:
                assert provider is not None
                try:
                    turn = await asyncio.to_thread(provider.complete, session_id, messages,
                                                   list(TOOL_SCHEMAS.values()))
                except ProviderError as e:
                    await self._step(session_id, "assistant", {
                        "text": f"Model call failed: {e}. Retry, or switch to REPLAY.", "error": True})
                    return RunResult(step - 1, "provider_error", proposals)
                if turn.usage:
                    await self.emit("llm.call", {k: turn.usage.get(k) for k in (
                        "id", "provider", "model", "input_tokens", "output_tokens", "cost_inr",
                        "duration_ms")}, session_id)

            if turn.text:
                payload: dict[str, Any] = {"text": turn.text}
                if provider is not None:  # LIVE: the model only ever saw tokens; show real values locally
                    shown = Shield(self.conn).rehydrate_for_display(turn.text, session_id)
                    if shown != turn.text:
                        payload = {"text": shown, "text_redacted": turn.text}
                await self._step(session_id, "assistant", payload)
            if turn.tool_call is None:
                return RunResult(step, "done", proposals)

            call = turn.tool_call
            await self._step(session_id, "tool_call", {"name": call.name, "arguments": call.args})
            outcome_proposal: dict[str, Any] | None = None
            try:
                outcome = dispatch(call.name, call.args, self.deps, session_id=session_id,
                                   tainted=is_tainted(self.conn, session_id))
                result = outcome.result
                outcome_proposal = outcome.proposal
                if outcome.untrusted_hits:
                    result = self._quarantine_untrusted(result, outcome.untrusted_hits)
                    for hit in outcome.untrusted_hits:
                        source_type, source_ref = source_ref_for(hit)
                        if source_ref in tainted_refs:
                            continue
                        tainted_refs.add(source_ref)
                        raise_taint(self.conn, session_id, source_type=source_type,
                                    source_ref=source_ref, doc_id=hit.doc_id, chunk_id=hit.chunk_id,
                                    reason=f"agent read untrusted content from {hit.filename}")
                        await self.emit("taint.raised", {"source_type": source_type,
                                                         "source_ref": source_ref,
                                                         "filename": hit.filename,
                                                         "reason": "untrusted content entered the "
                                                                   "agent's context"}, session_id)
            except ToolError as e:
                result = {"error": str(e)}
            except Exception as e:  # tool backends (e.g. Postgres down) must not kill the run
                result = {"error": f"{call.name} failed: {type(e).__name__}"}
            await self._step(session_id, "tool_result", {"name": call.name, **result})

            messages.append({"role": "assistant", "content": [
                *([{"type": "text", "text": turn.text}] if turn.text else []),
                {"type": "tool_use", "id": turn.usage.get("tool_use_id") or f"call_{step}",
                 "name": call.name, "input": call.args}]})
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": turn.usage.get("tool_use_id") or f"call_{step}",
                 "content": json.dumps(result, ensure_ascii=False)}]})

            if outcome_proposal is not None:
                proposals.append(outcome_proposal)
                if outcome_proposal.get("decision") != "auto":
                    return RunResult(step, "proposal", proposals)

        await self._step(session_id, "assistant", {"text": f"Stopped after {MAX_STEPS} steps.",
                                                   "error": True})
        return RunResult(MAX_STEPS, "step_limit", proposals)

    @staticmethod
    def _quarantine_untrusted(result: dict[str, Any], untrusted: list[Any]) -> dict[str, Any]:
        """Wrap untrusted hit text so the model sees it as data (system prompt rule)."""
        ids = {h.chunk_id for h in untrusted}
        hits = []
        for h in result.get("hits", []):
            if h["chunk_id"] in ids:
                ref = next(source_ref_for(u)[1] for u in untrusted if u.chunk_id == h["chunk_id"])
                h = {**h, "text": wrap_untrusted(h["text"], f"{h['filename']} {ref}")}
            hits.append(h)
        return {**result, "hits": hits}
