"""Detector table (spec 5.2), as data. Order matters: earlier detectors win overlaps."""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from app.shield.entropy import high_entropy
from app.shield.validators import digits_only, luhn_valid, verhoeff_valid

Kind = Literal["secret", "pii"]
Confidence = Literal["high", "medium"]

# Our own tokens (<SECRET_01>, <PAN_03>, ...). Never re-detected, so redaction is idempotent.
TOKEN_RE = re.compile(r"<(SECRET|AADHAAR|PAN|CARD|PHONE|EMAIL)_(\d{2,})>")


@dataclass(frozen=True)
class Detector:
    name: str
    kind: Kind
    confidence: Confidence
    label: str                      # token label: <LABEL_nn>
    pattern: re.Pattern[str]
    group: int = 0                  # capture group holding the sensitive value
    validator: Callable[[str], bool] | None = None


def _not_placeholder(v: str) -> bool:
    low = v.lower().strip("\"'")
    if low in {"changeme", "change_me", "password", "secret", "none", "null", "true", "false"}:
        return False
    if set(low) <= {"x", "*", "."}:
        return False
    if low.startswith("<") and low.endswith(">"):
        return False
    return not low.startswith("${")


def _jwt_header_is_json(v: str) -> bool:
    head = v.split(".", 1)[0]
    try:
        decoded = base64.urlsafe_b64decode(head + "=" * (-len(head) % 4))
        return isinstance(json.loads(decoded), dict)
    except (ValueError, UnicodeDecodeError):
        return False


def _aadhaar(v: str) -> bool:
    return len(digits_only(v)) == 12 and verhoeff_valid(v)


def _card(v: str) -> bool:
    ds = digits_only(v)
    return 13 <= len(ds) <= 19 and luhn_valid(ds) and not _aadhaar(v)


DETECTORS: tuple[Detector, ...] = (
    Detector("aws_access_key", "secret", "high", "SECRET",
             re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    Detector("aws_secret_key", "secret", "high", "SECRET",
             re.compile(r"(?i)aws_secret_access_key\s*[=:]\s*[\"']?([A-Za-z0-9/+=]{40})"), group=1),
    Detector("password_in_url", "secret", "high", "SECRET",
             re.compile(r"://[^:/\s]+:([^@\s]{6,})@"), group=1),
    Detector("generic_secret", "secret", "high", "SECRET",
             re.compile(r"(?i)\b(?:api[_-]?key|secret|token|passwd|password)\b\s*[=:]\s*[\"']?([^\s\"'#]{8,})"),
             group=1, validator=_not_placeholder),
    Detector("jwt", "secret", "high", "SECRET",
             re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
             validator=_jwt_header_is_json),
    # "Adjacent to = or :" is read as: the value right after an assignment.
    Detector("high_entropy", "secret", "medium", "SECRET",
             re.compile(r"[=:]\s?[\"']?([A-Za-z0-9+/=_-]{20,})"), group=1, validator=high_entropy),
    Detector("aadhaar", "pii", "high", "AADHAAR",
             re.compile(r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b"), validator=_aadhaar),
    Detector("pan", "pii", "high", "PAN",
             re.compile(r"\b[A-Z]{3}[PCHFATBLJG][A-Z]\d{4}[A-Z]\b")),
    Detector("card", "pii", "high", "CARD",
             re.compile(r"\b(?:\d[ -]?){12,18}\d\b"), validator=_card),
    Detector("phone_in", "pii", "medium", "PHONE",
             re.compile(r"(?<!\d)(?:\+91[\s-]?|0)?[6-9]\d{9}(?!\d)")),
    Detector("email", "pii", "medium", "EMAIL",
             re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
)


@dataclass(frozen=True)
class Match:
    detector: Detector
    start: int
    end: int
    value: str


def find_matches(text: str) -> list[Match]:
    """All detector hits, in text order. A hit overlapping an earlier (higher-priority)
    hit or one of our own tokens is dropped, so every character is redacted at most once."""
    taken: list[tuple[int, int]] = [(m.start(), m.end()) for m in TOKEN_RE.finditer(text)]
    found: list[Match] = []
    for det in DETECTORS:
        for m in det.pattern.finditer(text):
            start, end = m.span(det.group)
            value = m.group(det.group)
            if not value or any(start < e and s < end for s, e in taken):
                continue
            if det.validator and not det.validator(value):
                continue
            taken.append((start, end))
            found.append(Match(det, start, end, value))
    return sorted(found, key=lambda x: x.start)
