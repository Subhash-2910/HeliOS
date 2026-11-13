"""Chat prompt -> approved workflow (spec 5.7 matching rule, P2).

"Monthly invoice report for October" in the agent chat replays the approved workflow with zero
LLM calls instead of waking the model. Deterministic: one pattern per intent_key, plus a parser
for the parameters (only `month` today). Deliberately narrow:

- only read-only workflows (tables_written empty) start from chat; writes need the Run button
- a prompt with a write verb never matches, so it reaches the agent and the Eye as usual
- every required parameter must be found in the prompt, otherwise no match
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.schemas import WorkflowDefinition

PATTERNS: dict[str, re.Pattern[str]] = {
    "monthly_invoice_report": re.compile(
        r"\binvoices?\s+(?:report|summary|totals?)\b"
        r"|\b(?:report|summary|totals?)\s+(?:of|on|for)\s+(?:the\s+)?invoices?\b",
        re.IGNORECASE),
}
WRITE_VERBS = re.compile(
    r"\b(?:delete|drop|truncate|update|insert|remove|alter|merge|purge|wipe|change|modify|"
    r"void|cancel|clean\s*up|dedupe|fix|set)\b", re.IGNORECASE)

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], start=1)}
_MONTH_NAME = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b(?:\s*,?\s*(\d{4}))?",
    re.IGNORECASE)
_ISO_MONTH = re.compile(r"\b(\d{4})-(0[1-9]|1[0-2])\b")
_MAY_CONTEXT = re.compile(r"\b(?:for|in|of|during)\s+$", re.IGNORECASE)
_RELATIVE = re.compile(r"\b(last|previous|this|current)\s+month\b", re.IGNORECASE)


@dataclass(frozen=True)
class Match:
    workflow: WorkflowDefinition
    params: dict[str, Any]


def _month_no(name: str) -> int:
    name = name.lower()
    return next(n for full, n in MONTHS.items() if full.startswith(name[:3]))


def parse_month(text: str, today: date) -> str | None:
    """'October' -> the most recent October up to this month; 'Oct 2026', '2026-10',
    'last month', 'this month'. None if no month or more than one different month."""
    found: set[str] = set()
    for y, m in _ISO_MONTH.findall(text):
        found.add(f"{y}-{m}")
    for hit in _MONTH_NAME.finditer(text):
        name, year = hit.group(1), hit.group(2)
        if name.lower() == "may" and not year and not _MAY_CONTEXT.search(text[:hit.start()]):
            continue  # "may I see ..." is not a month; "for May" / "May 2026" are
        m = _month_no(name)
        y = int(year) if year else (today.year if m <= today.month else today.year - 1)
        found.add(f"{y}-{m:02d}")
    for which in _RELATIVE.findall(text):
        y, m = today.year, today.month
        if which.lower() in ("last", "previous"):
            y, m = (y - 1, 12) if m == 1 else (y, m - 1)
        found.add(f"{y}-{m:02d}")
    return found.pop() if len(found) == 1 else None


def find(prompt: str, workflows: list[WorkflowDefinition], today: date) -> Match | None:
    if WRITE_VERBS.search(prompt):
        return None
    for wf in workflows:
        pattern = PATTERNS.get(wf.intent_key)
        if pattern is None or wf.envelope.tables_written or not pattern.search(prompt):
            continue
        params: dict[str, Any] = {}
        for name, spec in wf.param_schema.items():
            value = parse_month(prompt, today) if spec.type == "month" else None
            if value is None:
                if spec.required:
                    break
                continue
            params[name] = value
        else:
            return Match(wf, params)
    return None
