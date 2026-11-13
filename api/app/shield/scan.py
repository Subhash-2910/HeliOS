"""Scan, redact and rehydrate (spec 5.2)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from ulid import ULID

from app.schemas import ScanFinding
from app.shield.detectors import TOKEN_RE, find_matches
from app.shield.vault import Vault

Direction = Literal["upload", "outbound"]


class SecretTokenError(ValueError):
    """A SECRET token reached an action. The Eye blocks such SQL; it is never rehydrated."""


def mask(value: str) -> str:
    """AKIAIOSFODNN7EXAMPLE -> AKIA************MPLE. Short values are fully masked."""
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "*" * (len(value) - 8) + value[-4:]


@dataclass
class TextScan:
    redacted: str
    findings: list[ScanFinding] = field(default_factory=list)

    @property
    def quarantine(self) -> bool:
        return any(f.kind == "secret" and f.confidence == "high" for f in self.findings)


@dataclass
class UploadScan:
    units: list[str]                         # redacted text units, same order as the input
    findings: list[ScanFinding]
    quarantine: bool                         # any high-confidence secret: do not index


class Shield:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.vault = Vault(conn)

    # ------------------------------------------------------------ core

    def scan_text(self, text: str, scope_id: str, direction: Direction, *,
                  doc_id: str | None = None, llm_call_id: str | None = None,
                  line_offset: int = 0) -> TextScan:
        matches = find_matches(text)
        if not matches:
            return TextScan(text)
        out: list[str] = []
        findings: list[ScanFinding] = []
        pos = 0
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        for m in matches:
            token = self.vault.get_or_create(scope_id, m.detector.label, m.value)
            out.append(text[pos:m.start])
            out.append(token)
            pos = m.end
            line = line_offset + text.count("\n", 0, m.start) + 1
            f = ScanFinding(
                id=f"find_{ULID()}", doc_id=doc_id, direction=direction,
                detector=m.detector.name, kind=m.detector.kind, token=token, line=line,
                confidence=m.detector.confidence, masked_preview=mask(m.value))
            findings.append(f)
            self.conn.execute(
                "INSERT INTO scan_findings (id, doc_id, llm_call_id, direction, detector, kind, token,"
                ' line, start, "end", confidence, masked_preview, created_at)'
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (f.id, doc_id, llm_call_id, direction, f.detector, f.kind, token, line,
                 m.start, m.end, f.confidence, f.masked_preview, now))
        out.append(text[pos:])
        self.conn.commit()
        return TextScan("".join(out), findings)

    # ------------------------------------------------------------ uploads

    def scan_upload(self, units: list[str], doc_id: str) -> UploadScan:
        """Scan every text unit of one document; tokens are scoped to the document."""
        redacted: list[str] = []
        findings: list[ScanFinding] = []
        line_offset = 0
        for unit in units:
            r = self.scan_text(unit, doc_id, "upload", doc_id=doc_id, line_offset=line_offset)
            redacted.append(r.redacted)
            findings.extend(r.findings)
            line_offset += unit.count("\n") + 1
        quarantine = any(f.kind == "secret" and f.confidence == "high" for f in findings)
        return UploadScan(redacted, findings, quarantine)

    # ------------------------------------------------------------ outbound (LLM payloads)

    def redact_outbound(self, payload: Any, session_id: str,
                        llm_call_id: str | None = None) -> tuple[Any, list[ScanFinding]]:
        """Redact every string inside a JSON-like payload (messages, tool results).
        Never quarantines: the payload is redacted and sent. Tokens are session-scoped,
        so the same email is the same token across a whole conversation."""
        findings: list[ScanFinding] = []

        def walk(node: Any) -> Any:
            if isinstance(node, str):
                r = self.scan_text(node, session_id, "outbound", llm_call_id=llm_call_id)
                findings.extend(r.findings)
                return r.redacted
            if isinstance(node, list):
                return [walk(x) for x in node]
            if isinstance(node, tuple):
                return tuple(walk(x) for x in node)
            if isinstance(node, dict):
                return {k: walk(v) for k, v in node.items()}
            return node

        return walk(payload), findings

    # ------------------------------------------------------------ rehydration

    def rehydrate_pii(self, text: str, scope_id: str) -> str:
        """Swap PII tokens back to real values, locally, just before a dry run.
        SECRET tokens are never rehydrated: raises SecretTokenError (the Eye blocks)."""

        def sub(m: Any) -> str:
            if m.group(1) == "SECRET":
                raise SecretTokenError(f"{m.group(0)} in an action")
            value = self.vault.lookup(scope_id, m.group(0))
            return value if value is not None else m.group(0)

        return TOKEN_RE.sub(sub, text)

    def rehydrate_for_display(self, text: str, scope_id: str) -> str:
        """For showing a model's answer to the local user (P1-1): PII tokens become the real
        values again, on this machine only. SECRET tokens stay tokens: never shown, never sent."""

        def sub(m: Any) -> str:
            if m.group(1) == "SECRET":
                return m.group(0)
            value = self.vault.lookup(scope_id, m.group(0))
            return value if value is not None else m.group(0)

        return TOKEN_RE.sub(sub, text)

    @staticmethod
    def contains_secret_token(text: str) -> bool:
        return any(m.group(1) == "SECRET" for m in TOKEN_RE.finditer(text))
