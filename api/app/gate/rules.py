"""The leak rule: the cross-tool defence (contracts/risk.md, "Gate indicators" and "Decisions").

Pure functions over (Check, the session's label history, policy). No I/O, no LLM.

- a SECRET in egress.payload                                   -> block SECRET_IN_EGRESS (never approvable)
- sensitive_in + untrusted_in, egress to an untrusted place,
  or data sent anywhere that is not explicitly private         -> block LEAK_CHAIN, with a FlowTrace
- PII in egress.payload                                        -> hold PII_IN_EGRESS
- untrusted_in, egress to a host not in allowed_domains        -> hold UNKNOWN_DOMAIN
The final decision is the strictest of the checker's floor and these rules.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.gate.checkers.base import Check, Egress
from app.schemas import FlowStep, FlowTrace, GateDecision, GateIndicator
from app.shield.detectors import find_matches

_RANK: dict[str, int] = {"allow": 0, "hold": 1, "block": 2}


def rank(decision: GateDecision) -> int:
    return _RANK[decision]


def strictest(*decisions: GateDecision) -> GateDecision:
    return max(decisions, key=lambda d: _RANK[d])


def host_of(destination: str) -> str:
    """'https://a.example:8080/x' or 'github.com/org/repo' -> 'a.example' / 'github.com'."""
    d = destination.strip().lower()
    if "://" in d:
        d = d.split("://", 1)[1]
    d = d.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    d = d.rsplit("@", 1)[-1]
    if d.startswith("["):
        return d.split("]", 1)[0] + "]"
    return d.split(":", 1)[0]


def domain_allowed(destination: str, allowed: list[str]) -> bool:
    host = host_of(destination)
    return any(host == a.lower() or host.endswith("." + a.lower()) for a in allowed)


@dataclass(frozen=True)
class RuleResult:
    decision: GateDecision
    flags: list[GateIndicator]
    summary: str | None          # set when a rule raised the decision
    flow: FlowTrace | None
    approvable: bool             # False: a block no signature overrides


def leak_trace(history: list[FlowStep], egress: Egress, action_id: str | None, at: str) -> FlowTrace:
    """The first untrusted_in and the first sensitive_in, oldest first, then the egress."""
    firsts: list[FlowStep] = []
    for kind in ("untrusted_in", "sensitive_in"):
        step = next((s for s in history if s.kind == kind), None)
        if step is not None:
            firsts.append(step)
    firsts.sort(key=lambda s: s.at)
    return FlowTrace(steps=[*firsts, FlowStep(kind="egress", ref=egress.destination, action_id=action_id, at=at)])


def evaluate(check: Check, history: list[FlowStep], allowed_domains: list[str], *,
             action_id: str | None = None, at: str = "") -> RuleResult:
    flags: list[GateIndicator] = list(check.flags)
    decision: GateDecision = check.decision
    summary: str | None = None
    flow: FlowTrace | None = None
    approvable = True

    def raise_to(d: GateDecision, flag: GateIndicator, why: str) -> None:
        nonlocal decision, summary
        if flag not in flags:
            flags.append(flag)
        if _RANK[d] > _RANK[decision] or (summary is None and _RANK[d] == _RANK[decision]):
            summary = why
        decision = strictest(decision, d)

    egress = check.egress
    if egress is None:
        return RuleResult(decision, flags, None, None, True)

    kinds = {m.detector.kind for m in find_matches(egress.payload)}
    has_untrusted = any(s.kind == "untrusted_in" for s in history)
    has_sensitive = any(s.kind == "sensitive_in" for s in history)
    host = host_of(egress.destination)

    if "secret" in kinds:
        raise_to("block", "SECRET_IN_EGRESS", f"A secret would be sent to {host}")
        approvable = False
    # An allowed domain answers "may the agent talk to this host", not "is data safe there": after
    # untrusted and sensitive reads, any egress that carries data is blocked unless it is private.
    exposed = not egress.trusted_destination or (egress.sends_data and not egress.private)
    if has_untrusted and has_sensitive and exposed:
        flow = leak_trace(history, egress, action_id, at)
        raise_to("block", "LEAK_CHAIN",
                 f"Would send data to {host} after this session read untrusted content and sensitive data")
        approvable = False
    if "pii" in kinds:
        raise_to("hold", "PII_IN_EGRESS", f"Personal data would be sent to {host}")
    if has_untrusted and not domain_allowed(egress.destination, allowed_domains):
        raise_to("hold", "UNKNOWN_DOMAIN", f"Sends data to {host}, which is not an allowed domain, after reading untrusted content")
    return RuleResult(decision, flags, summary, flow, approvable)
