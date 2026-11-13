"""GET /api/llm-calls: the outbound inspector lists every LLM call with the redacted payload
that left the machine and the vault tokens in it, newest first, optionally for one session."""

from __future__ import annotations

import json
import sqlite3

from fastapi.testclient import TestClient

from app import schemas as S
from app.main import app


def add_call(conn: sqlite3.Connection, call_id: str, session_id: str, created_at: str) -> None:
    conn.execute(
    "INSERT INTO llm_calls (id, session_id, provider, model, input_tokens, output_tokens, cost_inr,"
    " duration_ms, payload_redacted, tokens_used, created_at) VALUES (?, ?, 'anthropic', 'claude-sonnet',"
    " 120, 30, 0.42, 900, ?, ?, ?)",
    (call_id, session_id, json.dumps({"messages": [{"role": "user", "content": "key <SECRET_01>"}]}),
     json.dumps(["<SECRET_01>"]), created_at))
    conn.commit()


def test_lists_calls_newest_first_with_the_redacted_payload(seeded_app: sqlite3.Connection) -> None:
    add_call(seeded_app, "llm_a", "sess_one", "2026-01-01T00:00:01Z")
    add_call(seeded_app, "llm_b", "sess_two", "2026-01-01T00:00:02Z")
    with TestClient(app) as client:
        original, app.state.db = app.state.db, seeded_app
        try:
            check(client)
        finally:
            app.state.db = original


def check(client: TestClient) -> None:
    body = S.LlmCallsResponse.model_validate(client.get("/api/llm-calls").json())
    assert [c.id for c in body.calls] == ["llm_b", "llm_a"]
    assert body.calls[0].tokens_used == ["<SECRET_01>"]
    assert "<SECRET_01>" in json.dumps(body.calls[0].payload_redacted)

    one = S.LlmCallsResponse.model_validate(client.get("/api/llm-calls?session_id=sess_one").json())
    assert [c.id for c in one.calls] == ["llm_a"]

    limited = S.LlmCallsResponse.model_validate(client.get("/api/llm-calls?limit=1").json())
    assert len(limited.calls) == 1
