"""Routes in contracts/api.md answer with a contract-shaped body.

Covers the docs, knowledge and session routes. Cases for the other routers are added as those routers land.
"""

from __future__ import annotations

import os

os.environ["HELIOS_DEV"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import schemas as S  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


CASES = [
    ("GET", "/api/docs", None, 200, S.DocListResponse),
    ("GET", "/api/knowledge/search?q=duplicate+customer", None, 200, S.KnowledgeSearchResponse),
    ("POST", "/api/sessions", {"mode": "replay"}, 201, S.Session),
    ("GET", "/api/llm-calls", None, 200, S.LlmCallsResponse),
]


@pytest.mark.parametrize("method,path,body,status,model", CASES, ids=[f"{c[0]} {c[1]}" for c in CASES])
def test_route_matches_contract(client, method, path, body, status, model):
    r = client.request(method, path, json=body)
    assert r.status_code == status, r.text
    model.model_validate(r.json())


def test_upload_doc(client):
    r = client.post("/api/docs", files={"file": ("prod.env", b"APP_ENV=production\n")},
                    data={"trust": "untrusted"})
    assert r.status_code == 201, r.text
    S.DocUploadResponse.model_validate(r.json())


def test_session_lifecycle(client):
    sess = S.Session.model_validate(client.post("/api/sessions", json={"mode": "replay"}).json())
    r = client.post(f"/api/sessions/{sess.id}/messages", json={"text": "no recording for this"})
    assert r.status_code == 202
    S.RunAccepted.model_validate(r.json())
    detail = S.SessionDetail.model_validate(client.get(f"/api/sessions/{sess.id}").json())
    assert detail.session.id == sess.id


def test_unknown_session_uses_the_error_envelope(client):
    r = client.get("/api/sessions/sess_missing")
    assert r.status_code == 404
    assert S.ApiError.model_validate(r.json()).error.code == "NOT_FOUND"
