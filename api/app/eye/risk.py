"""Risk score and decision (contracts/risk.md, spec 4.7). Pure functions: no I/O.

    score = w.impact*impact + w.sensitivity*sensitivity + w.taint*taint + w.structure*structure

A floor raises the score before the thresholds are applied. Hard rules do not depend on the
weights: no WHERE always freezes, DDL always freezes, a tainted session never auto-approves a write.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.eye.policy import Policy

Decision = Literal["auto", "review", "frozen", "blocked"]
TERM_DP = 4      # terms are reported to 4 decimals; the score is computed from the reported terms


@dataclass(frozen=True)
class Assessment:
    risk: dict[str, Any]          # RiskBreakdown
    decision: Decision
    raw_score: float              # before the floor, rounded like the score
    floor_applied: bool


def impact_ratio(direct_rows: int, total_rows: int) -> float:
    if direct_rows <= 0:
        return 0.0
    if total_rows <= 0:
        return 1.0
    return round(min(direct_rows / total_rows, 1.0), TERM_DP)


def structure_term(indicators: list[str], policy: Policy) -> float:
    return round(min(sum(policy.structure_terms.get(i, 0.0) for i in dict.fromkeys(indicators)), 1.0), TERM_DP)


def breakdown(*, impact: float, sensitivity: float, taint: float, structure: float,
              policy: Policy, floor: float | None) -> tuple[dict[str, Any], float]:
    """-> (RiskBreakdown dict, score before the floor)."""
    w = policy.weights
    raw = w["impact"] * impact + w["sensitivity"] * sensitivity + w["taint"] * taint + w["structure"] * structure
    score = round(max(raw, floor or 0.0), 2)
    return ({"impact": impact, "sensitivity": sensitivity, "taint": taint, "structure": structure,
             "weights": {k: w[k] for k in ("impact", "sensitivity", "taint", "structure")},
             "floor": floor, "score": score}, round(raw, 2))


def assess(*, statement_type: str, direct_rows: int, total_rows: int, touched_tables: list[str],
           proposal_tainted: bool, session_tainted: bool, indicators: list[str],
           policy: Policy, simulated: bool = True) -> Assessment:
    """`indicators` may contain NO_WHERE, CASCADE and DDL (the structural ones are scored).
    `simulated=False` means the dry run could not complete, which always freezes."""
    t = policy.thresholds
    if statement_type == "SELECT":
        risk, raw = breakdown(impact=0.0, sensitivity=0.0, taint=0.0, structure=0.0, policy=policy, floor=None)
        return Assessment(risk, "auto", raw, False)

    ddl = statement_type in ("DDL", "OTHER")
    floor = t["ddl_floor"] if ddl else t["no_where_floor"] if "NO_WHERE" in indicators else None
    structural = [*indicators, "DDL"] if ddl and "DDL" not in indicators else indicators
    risk, raw = breakdown(
        impact=1.0 if ddl else impact_ratio(direct_rows, total_rows),
        sensitivity=policy.sensitivity(touched_tables),
        taint=1.0 if proposal_tainted else 0.0,
        structure=structure_term(structural, policy), policy=policy, floor=floor)

    score = risk["score"]
    decision: Decision
    if ddl or floor is not None or not simulated or score >= t["frozen"]:
        decision = "frozen"
    elif score >= t["review"] or session_tainted:
        decision = "review"      # a tainted session never auto-approves a write
    else:
        decision = "auto"
    return Assessment(risk, decision, raw, floor is not None and raw < floor)
