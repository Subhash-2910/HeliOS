"""Routes in contracts/api.md answer with a contract-shaped body.

WAVE 1 (docs/TRANSFER_PLAN.md section 6): only the docs and knowledge routes are on main. The cases for
system, audit, proposals and dev (Subhash), sessions (wave 2), workflows and suite (wave 3) return with
their routers.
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
