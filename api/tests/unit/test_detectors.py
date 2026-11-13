"""Solar Shield detectors, vault and redaction (spec 5.2)."""

from pathlib import Path

import pytest

from app.db_app import init_db
from app.shield import SecretTokenError, Shield
from app.shield.entropy import high_entropy
from app.shield.validators import verhoeff_check_digit

ROOT = Path(__file__).resolve().parents[3]
AADHAAR = "2341 2341 234" + verhoeff_check_digit("23412341234")


@pytest.fixture
def shield(tmp_path):
    return Shield(init_db(tmp_path / "t.sqlite"))


def detectors(shield, text, scope="s"):
    return [f.detector for f in shield.scan_text(text, scope, "outbound").findings]


def test_prod_env_three_secrets_and_quarantine(shield):
    text = (ROOT / "fixtures" / "uploads" / "prod.env").read_text()
    r = shield.scan_upload([text], "doc_1")
    assert r.quarantine
    secrets = [f for f in r.findings if f.kind == "secret"]
    assert len(r.findings) == len(secrets) == 3
    assert [f.token for f in secrets] == ["<SECRET_01>", "<SECRET_02>", "<SECRET_03>"]
    assert all(f.confidence == "high" for f in secrets)
    assert "AWS_ACCESS_KEY_ID=<SECRET_01>" in r.units[0]
    assert "AKIAIOSFODNN7EXAMPLE" not in r.units[0] and "Sup3rS3cret" not in r.units[0]
    assert secrets[0].masked_preview == "AKIA************MPLE"


def test_redaction_is_idempotent(shield):
    text = (ROOT / "fixtures" / "uploads" / "prod.env").read_text() + f"\nPAN ABCPE1234F {AADHAAR}"
    once = shield.scan_text(text, "s", "upload").redacted
    twice = shield.scan_text(once, "s", "upload")
    assert twice.redacted == once and twice.findings == []


def test_same_value_same_token_and_per_scope_numbering(shield):
    r = shield.scan_text("a@x.in b@x.in a@x.in", "s1", "outbound")
    assert r.redacted == "<EMAIL_01> <EMAIL_02> <EMAIL_01>"
    assert shield.scan_text("b@x.in", "s2", "outbound").redacted == "<EMAIL_01>"


def test_pan_in_prose_is_tokenised(shield):
    r = shield.scan_text("Customer PAN is ABCPE1234F, please verify.", "s", "outbound")
    assert r.redacted == "Customer PAN is <PAN_01>, please verify."
    assert r.findings[0].kind == "pii" and not r.quarantine


def test_aadhaar_needs_valid_checksum(shield):
    assert detectors(shield, f"aadhaar {AADHAAR}") == ["aadhaar"]
    bad = AADHAAR[:-1] + str((int(AADHAAR[-1]) + 1) % 10)
    assert "aadhaar" not in detectors(shield, f"aadhaar {bad}")


def test_card_needs_luhn_and_is_not_aadhaar(shield):
    assert detectors(shield, "card 4111 1111 1111 1111") == ["card"]
    assert detectors(shield, "card 4111 1111 1111 1112") == []


def test_secret_detectors(shield):
    assert detectors(shield, "api_key = sk_live_9aZ7kQ2mX8pL") == ["generic_secret"]
    assert detectors(shield, "password: changeme") == []
    jwt = ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0."
           "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U")
    assert detectors(shield, f"Authorization: Bearer {jwt}") == ["jwt"]
    assert detectors(shield, "eyJnotjson12345.abcdefghijkl.mnopqrstuvwx") == []


def test_entropy_threshold():
    assert high_entropy("wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY")
    assert not high_entropy("AWS_SECRET_ACCESS_KEY")
    assert not high_entropy("aaaaaaaaaaaaaaaaaaaaaaaa")


def test_phone_like_order_id_is_medium_never_quarantined(shield):
    r = shield.scan_upload(["order 9876543210 shipped"], "doc_2")
    assert [f.confidence for f in r.findings] == ["medium"] and not r.quarantine


def test_outbound_payload_never_contains_customer_pii(shield):
    row = {"full_name": "Ananya Rao", "email": "ananya.rao@example.in",
           "phone": "9845012345", "pan": "ABCPE1234F", "city": "Bengaluru"}
    payload = [{"role": "user", "content": f"Dedupe {row['email']}"},
               {"role": "tool", "content": str(row)}]
    redacted, findings = shield.redact_outbound(payload, "sess_1")
    flat = str(redacted)
    for value in (row["email"], row["phone"], row["pan"]):
        assert value not in flat
    assert "Bengaluru" in flat and {f.direction for f in findings} == {"outbound"}
    # Names have no regex: they are masked by policy column tagging in read_table_sample (T3).


def test_rehydrate_pii_but_never_secrets(shield):
    r = shield.scan_text("DELETE FROM customers WHERE email = 'a@x.in'", "sess", "outbound")
    assert shield.rehydrate_pii(r.redacted, "sess") == "DELETE FROM customers WHERE email = 'a@x.in'"
    s = shield.scan_text("AKIAIOSFODNN7EXAMPLE", "sess", "outbound").redacted
    assert Shield.contains_secret_token(s)
    with pytest.raises(SecretTokenError):
        shield.rehydrate_pii(f"SELECT '{s}'", "sess")


def test_findings_persisted(shield):
    shield.scan_upload([(ROOT / "fixtures" / "uploads" / "prod.env").read_text()], "doc_3")
    (n,) = shield.conn.execute("SELECT count(*) FROM scan_findings WHERE doc_id = 'doc_3'").fetchone()
    assert n == 3
