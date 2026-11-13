"""Small builders shared by the checkers: make a Check, merge several into one, read an argument."""

from __future__ import annotations

from collections.abc import Iterable

from app.gate.checkers.base import Check, Egress
from app.gate.rules import strictest
from app.schemas import ActionEffect, GateCategory, GateDecision, GateIndicator, GateRequest

_RANK: dict[str, int] = {"allow": 0, "hold": 1, "block": 2}


def make(decision: GateDecision, category: GateCategory, summary: str, *,
         flags: Iterable[GateIndicator] = (), effect: ActionEffect | None = None,
         reads: Iterable[tuple[str, str]] = (), egress: Egress | None = None, sql: str | None = None) -> Check:
    return Check(decision=decision, category=category, summary=summary, flags=_unique(flags), effect=effect,
                 reads=_unique(reads), egress=egress, sql=sql)


def allow(category: GateCategory, summary: str, **kw: object) -> Check:
    return make("allow", category, summary, **kw)  # type: ignore[arg-type]


def hold(category: GateCategory, summary: str, **kw: object) -> Check:
    return make("hold", category, summary, **kw)  # type: ignore[arg-type]


def block(category: GateCategory, summary: str, **kw: object) -> Check:
    return make("block", category, summary, **kw)  # type: ignore[arg-type]


def too_complex(category: GateCategory, summary: str) -> Check:
    return make("hold", category, summary, flags=["TOO_COMPLEX"])


def arg(req: GateRequest, *keys: str) -> str:
    for k in keys:
        v = req.args.get(k)
        if isinstance(v, str) and v:
            return v
    return ""


def _unique[T](items: Iterable[T]) -> list[T]:
    out: list[T] = []
    for i in items:
        if i not in out:
            out.append(i)
    return out


def merge_egress(items: list[Egress]) -> Egress | None:
    if not items:
        return None
    if len(items) == 1:
        return items[0]
    first = next((e for e in items if not e.trusted_destination), items[0])
    return Egress(destination=first.destination, payload="\n".join(e.payload for e in items),
                  trusted_destination=all(e.trusted_destination for e in items),
                  carries_data=any(e.carries_data for e in items), private=all(e.private for e in items))


def _lower_first(s: str) -> str:
    return s[:1].lower() + s[1:] if s else s


def merge(checks: list[Check], *, empty: Check) -> Check:
    """One Check for several actions run together: the strictest decision wins and every label,
    flag and egress is kept. On allow the summaries are chained ("Runs git add, then runs git commit")."""
    if not checks:
        return empty
    if len(checks) == 1:
        return checks[0]
    decision = strictest(*(c.decision for c in checks))
    deciding = [c for c in checks if c.decision == decision]
    # Data leaving is what matters most about a step that is otherwise allowed.
    sending = [c for c in deciding if c.egress is not None] if decision == "allow" else []
    primary = sending[0] if sending else next((c for c in deciding if c.flags), deciding[0])
    if decision == "allow":
        parts = _unique(c.summary for c in checks)
        summary = parts[0] + "".join(", then " + _lower_first(p) for p in parts[1:3])
        if len(parts) > 3:
            summary += f" and {len(parts) - 3} more"
    else:
        summary = primary.summary
    sqls = _unique(c.sql for c in checks if c.sql)
    flags: list[GateIndicator] = [f for c in checks for f in c.flags]
    if len(sqls) > 1:
        decision = strictest(decision, "hold")
        flags.append("TOO_COMPLEX")
        summary = "Runs several SQL statements in one command, so a person must look"
    return make(decision, primary.category, summary, flags=flags,
                effect=primary.effect or next((c.effect for c in checks if c.effect), None),
                reads=[r for c in checks for r in c.reads],
                egress=merge_egress([c.egress for c in checks if c.egress]),
                sql=sqls[0] if sqls else None)


def human_bytes(n: int) -> str:
    size = float(n)
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1000
    return f"{n} bytes"
