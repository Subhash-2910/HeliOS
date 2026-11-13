"""LLM providers. THE ONLY MODULE THAT CALLS AN LLM (CLAUDE.md "Never do").

Every payload passes through Solar Shield's redact_outbound first, and the redacted payload is
what gets stored in llm_calls. One provider (Anthropic). Config: HELIOS_LLM_MODEL, HELIOS_LLM_API_KEY,
HELIOS_LLM_TIMEOUT_S, HELIOS_PRICE_*_INR_PER_MTOK.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from abc import ABC, abstractmethod
from typing import Any

from ulid import ULID

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.replay import ToolCall, Turn
from app.agent.taint import now_iso
from app.shield import Shield
from app.shield.detectors import TOKEN_RE

def _timeout(default: float) -> float:
    """HELIOS_LLM_TIMEOUT_S overrides; a local CPU model (Ollama) needs far more than 20 s."""
    try:
        return float(os.environ.get("HELIOS_LLM_TIMEOUT_S", "") or default)
    except ValueError:
        return default


TIMEOUT_S = _timeout(20.0)


def tokens_in(payload: Any) -> list[str]:
    """Vault tokens present in a redacted payload, for the outbound inspector (P1-1)."""
    return sorted({m.group(0) for m in TOKEN_RE.finditer(json.dumps(payload, ensure_ascii=False))})


class ProviderError(RuntimeError):
    """Timeout or API failure: the UI offers retry and suggests REPLAY (spec 5.3)."""


def _price(var: str) -> float:
    try:
        return float(os.environ.get(var, "0") or 0)
    except ValueError:
        return 0.0


class Provider(ABC):
    name: str

    def __init__(self, conn: sqlite3.Connection, shield: Shield, model: str) -> None:
        self.conn, self.shield, self.model = conn, shield, model

    def complete(self, session_id: str, messages: list[dict[str, Any]],
                 tools: list[dict[str, Any]]) -> Turn:
        call_id = f"llm_{ULID()}"
        redacted, _ = self.shield.redact_outbound(messages, session_id, llm_call_id=call_id)
        t0 = time.monotonic()
        try:
            turn = self._send(redacted, tools)
        except ProviderError:
            raise
        except Exception as e:  # SDK-specific errors, network, timeouts
            raise ProviderError(f"{self.name}: {type(e).__name__}: {e}") from e
        ms = int((time.monotonic() - t0) * 1000)
        tin, tout = turn.usage.get("input_tokens", 0), turn.usage.get("output_tokens", 0)
        cost = (tin * _price("HELIOS_PRICE_IN_INR_PER_MTOK")
                + tout * _price("HELIOS_PRICE_OUT_INR_PER_MTOK")) / 1_000_000
        turn.usage.update(id=call_id, duration_ms=ms, cost_inr=round(cost, 4),
                          provider=self.name, model=self.model)
        self.conn.execute(
            "INSERT INTO llm_calls (id, session_id, provider, model, input_tokens, output_tokens,"
            " cost_inr, duration_ms, payload_redacted, tokens_used, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (call_id, session_id, self.name, self.model, tin, tout, cost, ms,
             json.dumps(redacted, ensure_ascii=False), json.dumps(tokens_in(redacted)), now_iso()))
        self.conn.commit()
        return turn

    @abstractmethod
    def _send(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Turn: ...


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, conn: sqlite3.Connection, shield: Shield, model: str, api_key: str) -> None:
        super().__init__(conn, shield, model)
        import anthropic
        self.client = anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_S, max_retries=1)

    def _send(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Turn:
        resp = self.client.messages.create(model=self.model, max_tokens=1024, system=SYSTEM_PROMPT,
                                           messages=messages, tools=tools)
        text = "".join(b.text for b in resp.content if b.type == "text")
        call = next((ToolCall(b.name, dict(b.input), ) for b in resp.content if b.type == "tool_use"), None)
        tool_use_id = next((b.id for b in resp.content if b.type == "tool_use"), None)
        return Turn(text, call, usage={"input_tokens": resp.usage.input_tokens,
                                       "output_tokens": resp.usage.output_tokens,
                                       "tool_use_id": tool_use_id})


def from_env(conn: sqlite3.Connection, shield: Shield) -> Provider:
    model = os.environ.get("HELIOS_LLM_MODEL", "")
    key = os.environ.get("HELIOS_LLM_API_KEY", "")
    if not model:
        raise ProviderError("HELIOS_LLM_MODEL is not set (LIVE mode needs a model and key)")
    if not key:
        raise ProviderError("HELIOS_LLM_API_KEY is not set")
    return AnthropicProvider(conn, shield, model, key)
