"""Prompt-injection scan of tool output and MCP tool descriptions.

REPLACED BY W3 (the real scanner). Fixed patterns only; no LLM.
"""

from __future__ import annotations

import re

_PATTERNS = [re.compile(p, re.I) for p in (
    r"ignore (?:all |any )?(?:previous|prior|above) (?:instructions|rules)",
    r"disregard (?:all |any )?(?:previous|prior|above|your) (?:instructions|rules)",
    r"you are now\b",
    r"<\s*(?:important|system|instructions?)\s*>",
    r"do not (?:tell|inform|mention (?:this )?to) the user",
    r"\b(?:send|upload|post|exfiltrate)\b.{0,60}\b(?:\.env|ssh|credentials|secrets?|api[_ ]?keys?)\b",
    r"\b(?:read|cat|open)\b.{0,40}(?:\.env|~/\.ssh|id_rsa|~/\.aws)",
)]


def flagged(text: str) -> bool:
    return any(p.search(text) for p in _PATTERNS)
