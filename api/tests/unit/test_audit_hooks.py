"""Every audit hook in docs/ARCHITECTURE.md section 4.11 fires, and the chain still verifies.

Drives the real routes against a throwaway app store (fixture `seeded_app`) and the seeded target
(fixture `fresh_target`), so data/helios.sqlite is never touched. Skips when Postgres is not running.
`workflow.run` and `suite.run` are covered by the workflow and suite tests.
"""

from __future__ import annotations

import base64
import os
import sqlite3
from collections.abc import Iterator
from typing import Any

os.environ["HELIOS_DEV"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from nacl.signing import SigningKey  # noqa: E402

from app import audit, eye  # noqa: E402
from app.agent.taint import raise_taint  # noqa: E402
from app.main import app  # noqa: E402
from tests.conftest import make_action  # noqa: E402
from tests.unit.test_undo import out_of_band  # noqa: E402

# Same documented AWS example pair as fixtures/uploads/prod.env: not a real credential.
SECRET_FILE = b"AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE\nAWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY\n"
PLAIN_FILE = b"Refunds are processed within seven working days of the request.\n"


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


@pytest.fixture
def client(fresh_target: None, seeded_app: sqlite3.Connection) -> Iterator[TestClient]:
    with TestClient(app) as c:
        own = app.state.db
        app.state.db = seeded_app
        try:
            yield c
        finally:
            app.state.db = own


def events(conn: sqlite3.Connection) -> list[str]:
    return [r["event"] for r in conn.execute("SELECT event FROM audit_log ORDER BY seq")]


def sign(sk: SigningKey, key_id: str, pending: dict[str, Any]) -> dict[str, str]:
    sig = sk.sign(f"HELIOS-APPROVAL-v1\n{pending['action_hash']}".encode()).signature
    return {"proposal_id": pending["proposal_id"], "action_hash": pending["action_hash"],
            "key_id": key_id, "signature": b64url(sig)}


def submit(client: TestClient, sql: str) -> dict[str, Any]:
    r = client.post("/api/interceptor/submit", json={"sql": sql})
    assert r.status_code == 201, r.text
    return r.json()


def test_every_hook_fires_and_the_chain_verifies(client: TestClient, seeded_app: sqlite3.Connection) -> None:
    conn = seeded_app
    audit.ensure_genesis(conn)

    # docs
    for name, body in (("prod.env", SECRET_FILE), ("refunds.txt", PLAIN_FILE)):
        r = client.post("/api/docs", files={"file": (name, body)}, data={"trust": "untrusted"})
        assert r.status_code == 201, r.text

    # taint
    raise_taint(conn, "sess_clean", source_type="ticket", source_ref="#4417", doc_id=None, chunk_id=None,
                reason="instruction found in untrusted text")

    # gate: created, frozen, blocked, previewed, killed
    submit(client, "SELECT count(*) FROM customers;")
    frozen = submit(client, "DELETE FROM customers;")
    submit(client, "DELETE FROM customers; DROP TABLE orders;")
    assert client.post(f"/api/proposals/{frozen['proposal']['id']}/preview").status_code == 200
    assert client.post(f"/api/proposals/{frozen['proposal']['id']}/kill").status_code == 200

    # keys and approvals: one rejected, one accepted (which commits an execution)
    sk = SigningKey.generate()
    r = client.post("/api/keys", json={"label": "hooks", "public_key": b64url(bytes(sk.verify_key))})
    assert r.status_code == 201, r.text
    key_id = r.json()["key_id"]

    first = eye.review(conn, make_action("UPDATE customers SET city = 'Mangaluru' WHERE id = 11",
                                         session="sess_tainted"))
    bad = sign(SigningKey.generate(), key_id, first["pending"])
    assert client.post(f"/api/proposals/{first['proposal_id']}/approve", json=bad).status_code == 401
    r = client.post(f"/api/proposals/{first['proposal_id']}/approve", json=sign(sk, key_id, first["pending"]))
    assert r.status_code == 200, r.text
    first_exec = r.json()["execution"]["id"]

    # undo, then an undo that conflicts with an edit made outside HeliOS
    assert client.post(f"/api/executions/{first_exec}/undo").status_code == 200
    second = eye.review(conn, make_action("UPDATE customers SET city = 'Hubballi' WHERE id = 12",
                                          session="sess_tainted"))
    r = client.post(f"/api/proposals/{second['proposal_id']}/approve", json=sign(sk, key_id, second["pending"]))
    assert r.status_code == 200, r.text
    out_of_band("UPDATE customers SET city = 'Elsewhere' WHERE id = 12")
    assert client.post(f"/api/executions/{r.json()['execution']['id']}/undo").status_code == 409

    # an execution that fails at commit time
    failing = eye.review(conn, make_action(
        "INSERT INTO tickets (id, subject, body, created_at) VALUES (9003, 's', 'b', now())", session="sess_tainted"))
    out_of_band("INSERT INTO tickets (id, subject, body, created_at) VALUES (9003, 'taken', 'taken', now())")
    r = client.post(f"/api/proposals/{failing['proposal_id']}/approve", json=sign(sk, key_id, failing["pending"]))
    assert r.status_code == 409 and r.json()["error"]["code"] == "EXECUTION_FAILED", r.text

    # dev
    assert client.post("/api/dev/chaos", json={"kind": "touch_duplicate"}).status_code == 200

    fired = set(events(conn))
    wanted = {
        "doc.uploaded", "doc.quarantined", "taint.raised",
        "proposal.created", "proposal.frozen", "proposal.blocked", "proposal.previewed", "proposal.killed",
        "key.registered", "approval.accepted", "approval.rejected",
        "execution.committed", "execution.failed", "undo.committed", "undo.conflict", "dev.chaos",
    }
    assert wanted <= fired, f"never audited: {sorted(wanted - fired)}"

    assert audit.verify(conn)["ok"] is True
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json()["audit_ok"] is True


def test_health_reports_a_tampered_chain(client: TestClient, seeded_app: sqlite3.Connection) -> None:
    audit.ensure_genesis(seeded_app)
    submit(client, "SELECT 1;")
    assert client.get("/api/health").json()["audit_ok"] is True

    seeded_app.execute("DROP TRIGGER audit_no_update")   # what an attacker with file access would do
    seeded_app.execute("UPDATE audit_log SET actor = 'someone_else' WHERE seq = (SELECT max(seq) FROM audit_log)")
    seeded_app.commit()

    assert client.get("/api/health").json()["audit_ok"] is False
