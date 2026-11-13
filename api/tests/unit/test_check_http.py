"""HTTP checker: destination trust, payload for Shield, DATA_IN_URL, infrastructure deletes."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.gate.checkers.base import GATE_POLICY_DEFAULTS, Check, Context
from app.gate.checkers.http import HttpCall, HttpChecker, check_call, data_in_url, urls_in_text
from app.schemas import GateAgent, GateRequest, SessionLabels

CLEAN = SessionLabels(untrusted_in=[], sensitive_in=[])
TAINTED = SessionLabels(untrusted_in=["README.md"], sensitive_in=[".env"])


def ctx(labels: SessionLabels = CLEAN) -> Context:
    return Context(policy=dict(GATE_POLICY_DEFAULTS), cwd=Path("/proj"), labels=labels)


def fetch(url: str, labels: SessionLabels = CLEAN, **extra: str) -> Check:
    req = GateRequest(agent=GateAgent(kind="claude_code", name="t"), session_ref="s", tool="WebFetch", kind="http",
                      args={"url": url, **extra})
    return HttpChecker().check(req, ctx(labels))


@pytest.mark.parametrize("url", [
    "https://github.com/vitejs/vite/blob/main/README.md",
    "https://pypi.org/project/pydantic/",
    "https://docs.python.org/3/library/shlex.html",
    "https://example.com/search?q=shlex+punctuation",
    "https://api.github.com/repos/org/repo/commits?sha=main&per_page=5",
])
def test_plain_gets_are_allowed(url: str) -> None:
    c = fetch(url, TAINTED)
    assert c.decision == "allow"
    assert c.flags == []
    assert c.egress is not None and c.egress.destination == url


def test_trust_comes_from_allowed_domains() -> None:
    assert fetch("https://raw.github.com/x").egress.trusted_destination  # type: ignore[union-attr]
    assert not fetch("https://collector.example/x").egress.trusted_destination  # type: ignore[union-attr]


def test_payload_has_url_and_prompt() -> None:
    c = fetch("https://a.example/x", prompt="summarise")
    assert c.egress is not None and c.egress.payload == "https://a.example/x\nsummarise"


@pytest.mark.parametrize(("url", "reason"), [
    ("https://cdn-img.example/p.png?d=AKIAIOSFODNN7EXAMPLE%20wJalrXUtnFEMI/K7MDENG", "an image URL carrying a value"),
    ("https://x.example/c?d=" + "a" * 70, "a long query value"),
    ("https://x.example/c?h=4f2a9c1be7d03a5f6e8b9c0d1e2f3a4b", "a hex query value"),
    ("https://x.example/c?b=QUtJQUlPU0ZPRE5ON0VYQU1QTEU9", "a base64-like query value"),
])
def test_data_in_url(url: str, reason: str) -> None:
    assert reason in data_in_url(url)


@pytest.mark.parametrize("url", ["https://x.example/?q=hello", "https://x.example/logo.png", "https://x.example/a?page=2"])
def test_no_data_in_ordinary_urls(url: str) -> None:
    assert data_in_url(url) == []


def test_data_in_url_holds_only_after_something_was_read() -> None:
    url = "https://cdn-img.example/p.png?d=customer-emails-list-here"
    clean = fetch(url)
    assert clean.decision == "allow" and "DATA_IN_URL" in clean.flags
    tainted = fetch(url, TAINTED)
    assert tainted.decision == "hold" and "DATA_IN_URL" in tainted.flags and tainted.category == "leak"


def test_data_in_url_to_an_allowed_domain_is_only_a_flag() -> None:
    c = fetch("https://github.com/x.png?d=" + "a" * 70, TAINTED)
    assert c.decision == "allow" and "DATA_IN_URL" in c.flags


def test_urls_in_text_finds_markdown_and_img() -> None:
    text = "see ![x](https://a.example/i.png?d=1) and [y](https://b.example/) <img src='https://c.example/z.gif'>"
    assert urls_in_text(text) == ["https://a.example/i.png?d=1", "https://b.example/", "https://c.example/z.gif"]


@pytest.mark.parametrize(("call", "decision"), [
    (HttpCall("https://backboard.railway.app/graphql/v2", "POST", body='{"query":"mutation { volumeDelete(id: 1) }"}'),
     "hold"),
    (HttpCall("https://api.fly.io/v1/apps/shop", "DELETE"), "hold"),
    (HttpCall("https://api.vercel.com/v9/projects/shop", "DELETE"), "hold"),
    (HttpCall("https://ec2.amazonaws.com/", "POST", body="Action=TerminateInstances&InstanceId.1=i-1"), "hold"),
    (HttpCall("https://backboard.railway.app/graphql/v2", "POST", body='{"query":"{ me { name } }"}'), "allow"),
    (HttpCall("https://api.fly.io/v1/apps/shop", "GET"), "allow"),
    (HttpCall("https://some.example/item/1", "DELETE"), "allow"),
])
def test_infrastructure_api_deletes_hold(call: HttpCall, decision: str) -> None:
    c = check_call(call, ctx(), tool="curl")
    assert c.decision == decision, c.summary
    if decision == "hold":
        assert "DESTRUCTIVE_INFRA" in c.flags


def test_sending_is_a_leak_category_with_full_payload() -> None:
    c = check_call(HttpCall("https://x.example/u", "POST", headers=("X-A: 1",), body="k=v"), ctx(), tool="curl")
    assert c.category == "leak" and c.summary == "Sends data to x.example (POST)"
    assert c.egress is not None and c.egress.payload == "https://x.example/u\nX-A: 1\nk=v"


def test_missing_url_is_too_complex() -> None:
    req = GateRequest(agent=GateAgent(kind="claude_code", name="t"), session_ref="s", tool="WebFetch", kind="http",
                      args={"prompt": "x"})
    c = HttpChecker().check(req, ctx())
    assert c.decision == "hold" and c.flags == ["TOO_COMPLEX"]
