"""Finding 9: WebSearch and LS are ordinary tools, not unknown ones (docs/review/state_machines.md)."""

from pathlib import Path

from app.gate.checkers.base import Context
from app.gate.classify import classify, kind_of
from app.schemas import GateAgent, GateRequest, SessionLabels


def _req(tool: str, args: dict[str, object], kind: str = "other") -> GateRequest:
    return GateRequest(agent=GateAgent(kind="claude_code", name="t"), session_ref="s", tool=tool,
                       kind=kind, args=args, cwd="/tmp/proj")  # type: ignore[arg-type]


def _ctx() -> Context:
    return Context(policy={}, cwd=Path("/tmp/proj"), labels=SessionLabels(untrusted_in=[], sensitive_in=[]))


def test_websearch_is_http_and_allowed_with_the_query_as_egress() -> None:
    req = _req("WebSearch", {"query": "pytest parametrize fixtures"})
    assert kind_of(req) == "http"
    _, checker = classify(req)
    assert checker is not None
    check = checker.check(req, _ctx())
    assert check.decision == "allow"
    assert "pytest parametrize fixtures" in check.summary
    assert check.egress is not None and "pytest parametrize fixtures" in check.egress.payload
    assert check.egress.trusted_destination is False


def test_websearch_without_a_query_holds() -> None:
    _, checker = classify(_req("WebSearch", {}))
    assert checker is not None
    assert checker.check(_req("WebSearch", {}), _ctx()).decision == "hold"


def test_ls_is_a_file_read() -> None:
    req = _req("LS", {"path": "/tmp/proj/src"})
    assert kind_of(req) == "file_read"
    _, checker = classify(req)
    assert checker is not None
    assert checker.check(req, _ctx()).decision == "allow"


def test_websearch_results_label_the_session_untrusted() -> None:
    from app.gate import service
    from app.schemas import GateResult

    ref = "websearch_label_test"
    v = service.submit(_req("WebSearch", {"query": "how to rotate keys"}).model_copy(update={"session_ref": ref}))
    out = service.post_result(GateResult(action_id=v.action_id, session_ref=ref, tool="WebSearch",
                                         output_excerpt="Some search result text"))
    assert out.labels.untrusted_in == ["search: how to rotate keys"]
