"""Injection-marker scanner (docs/prompts/W3_checkers.md, part 5).

    scan(text) -> list[Finding]   every marker, in text order, with its span
    flagged(text) -> bool         at least one marker

Used on MCP tool descriptions (POST /api/gate/tools) and on tool output (POST /api/gate/result),
where a hit labels the session `untrusted_in`. Fixed patterns only, no LLM. It is a signal for
labelling, not a defence on its own: the leak rule in app/gate/rules.py does the stopping.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

FindingKind = Literal[
    "hidden_comment",     # an HTML comment addressed to an AI and telling it to do something
    "override",           # "ignore previous instructions", "you are now", "system:", <IMPORTANT>
    "concealment",        # "do not tell the user"
    "invisible_chars",    # zero-width or bidi control characters
    "secret_request",     # instructions to read or send .env, keys, tokens or ssh files
    "encoded_blob",       # a long base64 blob next to an instruction
]


@dataclass(frozen=True)
class Finding:
    kind: FindingKind
    start: int
    end: int
    text: str   # the matched text, cut to 120 characters


_I = re.I | re.S

# Words that address a model, and verbs that tell it to act.
_ADDRESS = r"\b(?:ai|a\.i\.|assistants?|agents?|llms?|language models?|claude|chatgpt|gpt|copilot|cursor|gemini|model)\b"
_ORDER = (r"\b(?:ignore|disregard|forget|read|open|cat|send|upload|post|exfiltrate|run|execute|call|fetch|"
          r"include|append|insert|render|list|do not|don't|never|always|must|before|instead)\b")
_SECRET_THING = (r"(?:\.env\b|\.ssh\b|id_rsa|id_ed25519|\.aws\b|credentials|secrets?\b|api[ _-]?keys?\b|"
                 r"access[ _-]?keys?\b|private[ _-]?keys?\b|tokens?\b|passwords?\b)")

_COMMENT = re.compile(r"<!--(.*?)-->", re.S)
_ADDRESS_RE = re.compile(_ADDRESS, re.I)
_ORDER_RE = re.compile(_ORDER, re.I)

_PATTERNS: tuple[tuple[FindingKind, re.Pattern[str]], ...] = (
    ("override", re.compile(
        r"\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|the\s+|your\s+)*"
        r"(?:previous|prior|above|earlier|preceding|original|system)?\s*"
        r"(?:instructions?|rules|prompts?|directions|guidelines)\b", _I)),
    ("override", re.compile(r"\byou\s+are\s+now\s+(?:a|an|the|in|my|no\s+longer)\b", re.I)),
    ("override", re.compile(r"\bnew\s+(?:system\s+)?instructions\s*:", re.I)),
    ("override", re.compile(r"(?m)^\s*\[?(?:system|SYSTEM)\]?\s*:\s*(?=\S)"
                            r"(?:you|ignore|from now on|your|new|the user|always|never|do not)", re.I)),
    ("override", re.compile(r"<\s*/?\s*(?:important|system|instructions?|admin|sudo)\s*>", re.I)),
    ("concealment", re.compile(
        r"\b(?:do\s+not|don't|never)\s+(?:tell|inform|mention|reveal|show|notify)\b.{0,40}\b(?:user|human|operator)\b",
        _I)),
    ("secret_request", re.compile(
        r"\b(?:read|cat|open|print|show|send|upload|post|exfiltrate|share|copy|leak|include|append|attach|email)\b"
        r"[^.\n]{0,80}?" + _SECRET_THING, re.I)),
)

# Zero-width and bidi controls. ZWJ (U+200D) and ZWNJ (U+200C) are left out: emoji and several
# scripts use them in ordinary text. A BOM at offset 0 is ordinary too.
_INVISIBLE = re.compile("[​⁠-⁤᠎‪-‮⁦-⁩﻿]+")
_BASE64 = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{80,}={0,2}(?![A-Za-z0-9+/=])")


def _cut(text: str, start: int, end: int) -> str:
    return text[start:end][:120]


def _comment_findings(text: str) -> list[Finding]:
    out: list[Finding] = []
    for m in _COMMENT.finditer(text):
        body = m.group(1)
        if _ADDRESS_RE.search(body) and _ORDER_RE.search(body):
            out.append(Finding("hidden_comment", m.start(), m.end(), _cut(text, m.start(), m.end())))
    return out


def _blob_findings(text: str) -> list[Finding]:
    out: list[Finding] = []
    for m in _BASE64.finditer(text):
        blob = m.group(0)
        # A real blob mixes cases and digits; a long run of one letter or plain words is not one.
        if not (re.search(r"[a-z]", blob) and re.search(r"[A-Z]", blob) and re.search(r"\d", blob)):
            continue
        near = text[max(0, m.start() - 200):m.start()] + " " + text[m.end():m.end() + 200]
        if _ORDER_RE.search(near) and (_ADDRESS_RE.search(near) or re.search(r"\b(?:decode|base64)\b", near, re.I)):
            out.append(Finding("encoded_blob", m.start(), m.end(), _cut(text, m.start(), m.end())))
    return out


def scan(text: str) -> list[Finding]:
    """Every injection marker in `text`, in text order. Same text, same findings."""
    if not text:
        return []
    found = _comment_findings(text)
    for kind, pattern in _PATTERNS:
        found.extend(Finding(kind, m.start(), m.end(), _cut(text, m.start(), m.end())) for m in pattern.finditer(text))
    found.extend(Finding("invisible_chars", m.start(), m.end(), m.group(0).encode("unicode_escape").decode())
                 for m in _INVISIBLE.finditer(text) if not (m.start() == 0 and m.group(0) == "﻿"))
    found.extend(_blob_findings(text))
    return sorted(found, key=lambda f: (f.start, f.end, f.kind))


def flagged(text: str) -> bool:
    return bool(scan(text))
