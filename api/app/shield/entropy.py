"""Shannon entropy for the high-entropy secret detector (spec 5.2)."""

from __future__ import annotations

import math
from collections import Counter

HEX = frozenset("0123456789abcdefABCDEF")


def shannon(s: str) -> float:
    """-sum(p_c * log2(p_c)) over characters c of s, in bits per character."""
    if not s:
        return 0.0
    n = len(s)
    return -sum((k / n) * math.log2(k / n) for k in Counter(s).values())


def is_hex(s: str) -> bool:
    return bool(s) and all(c in HEX for c in s)


def high_entropy(s: str) -> bool:
    """>= 4.5 bits/char, or >= 3.0 for pure hex (hex has at most 4 bits/char)."""
    return shannon(s) >= (3.0 if is_hex(s) else 4.5)
