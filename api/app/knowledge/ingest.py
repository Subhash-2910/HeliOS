"""Turn an uploaded file into scanned, redacted, indexed chunks (spec 5.1).

Order matters: units are scanned by the Solar Shield BEFORE anything is indexed.
A quarantined document (any high-confidence secret) is saved with zero chunks.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import mimetypes
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from pypdf import PdfReader
from ulid import ULID

from app.schemas import Doc, ScanFinding
from app.shield import Shield

log = logging.getLogger(__name__)

MAX_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 5000
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

Trust = Literal["trusted", "untrusted"]


class UnsupportedFile(ValueError):
    """Binary file, or a PDF with no extractable text (maps to 415 UNSUPPORTED)."""


class TooLarge(ValueError):
    """Upload exceeds MAX_BYTES (maps to 413 TOO_LARGE)."""


@dataclass
class IngestResult:
    doc: Doc
    findings: list[ScanFinding]
    created: bool                       # False: same sha256 already stored, nothing rescanned
    warnings: list[str] = field(default_factory=list)


@dataclass
class Unit:
    text: str
    meta: dict[str, Any] = field(default_factory=dict)


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------- parsing


def _decode(data: bytes) -> str:
    if b"\x00" in data:
        raise UnsupportedFile("binary file (contains NUL bytes); only text, PDF, SQL and CSV are supported")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UnsupportedFile("file is not valid UTF-8 text; only text, PDF, SQL and CSV are supported") from None


def _pdf_units(data: bytes) -> list[Unit]:
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(i, (p.extract_text() or "").strip()) for i, p in enumerate(reader.pages, start=1)]
    except Exception as e:  # pypdf raises many types on malformed/encrypted input
        raise UnsupportedFile(f"could not read PDF: {e}") from None
    units = [Unit(text, {"page": n}) for n, text in pages if text]
    if not units:
        raise UnsupportedFile("PDF has no extractable text (scanned image?); OCR is not supported")
    return units


def _csv_units(text: str) -> tuple[list[Unit], list[str]]:
    csv.field_size_limit(MAX_BYTES)
    reader = csv.DictReader(io.StringIO(text, newline=""))
    units: list[Unit] = []
    warnings: list[str] = []
    try:
        cols = [c for c in (reader.fieldnames or []) if c is not None]
        id_col = "ticket_id" if "ticket_id" in cols else ("id" if "id" in cols else None)
        for n, row in enumerate(reader, start=1):
            if n > MAX_CSV_ROWS:
                warnings.append(f"CSV truncated to the first {MAX_CSV_ROWS} rows")
                break
            body = "\n".join(f"{c}: {row.get(c) or ''}" for c in cols)
            meta: dict[str, Any] = {"row": n}
            if id_col:
                try:
                    meta["ticket_id"] = int(str(row.get(id_col) or "").strip())
                except ValueError:
                    pass
            units.append(Unit(body, meta))
    except csv.Error as e:
        raise UnsupportedFile(f"could not parse CSV: {e}") from None
    return units, warnings


_CREATE_TABLE_RE = re.compile(
    r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?("?[\w.]+"?)', re.IGNORECASE)


def _split_statements(sql: str) -> list[str]:
    """Split on top-level semicolons, ignoring ones in quotes, parentheses and comments.
    A leading comment stays attached to the statement after it."""
    out: list[str] = []
    buf: list[str] = []
    depth = 0
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if sql.startswith("--", i):
            j = sql.find("\n", i)
            j = n if j < 0 else j
            buf.append(sql[i:j])
            i = j
            continue
        if ch in "'\"":
            j = i + 1
            while j < n:
                if sql[j] == ch:
                    if j + 1 < n and sql[j + 1] == ch:  # doubled quote
                        j += 2
                        continue
                    break
                j += 1
            buf.append(sql[i:j + 1])
            i = j + 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == ";" and depth == 0:
            buf.append(";")
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    if "".join(buf).strip():
        out.append("".join(buf))
    return out


def _sql_units(text: str) -> list[Unit]:
    units: list[Unit] = []
    rest: list[str] = []
    for stmt in _split_statements(text):
        code = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("--")).strip()
        m = _CREATE_TABLE_RE.match(code)
        if m:
            units.append(Unit(stmt.strip(), {"table": m.group(1).strip('"')}))
        elif code:
            rest.append(stmt.strip())
    if rest:
        units.append(Unit("\n\n".join(rest), {"kind": "other_statements"}))
    return units


def parse(filename: str, data: bytes) -> tuple[list[Unit], list[str]]:
    name = filename.lower()
    if name.endswith(".pdf") or data[:5] == b"%PDF-":
        return _pdf_units(data), []
    text = _decode(data)
    if not text.strip():
        raise UnsupportedFile("file contains no text")
    if name.endswith(".csv"):
        units, warnings = _csv_units(text)
        if not units:
            raise UnsupportedFile("CSV has no data rows")
        return units, warnings
    if name.endswith(".sql"):
        units = _sql_units(text)
        return (units or [Unit(text)]), []
    return [Unit(text)], []


# ---------------------------------------------------------------- chunking


def split_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """~size-char chunks with `overlap` chars shared, breaking at whitespace when possible."""
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind("\n", start + size // 2, end), text.rfind(" ", start + size // 2, end))
            if cut > start:
                end = cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


# ---------------------------------------------------------------- storage


def _doc_from_row(r: sqlite3.Row) -> Doc:
    return Doc(id=r["id"], filename=r["filename"], mime=r["mime"], sha256=r["sha256"], trust=r["trust"],
               status=r["status"], size_bytes=r["size_bytes"], created_at=r["created_at"])


def _stored_findings(conn: sqlite3.Connection, doc_id: str) -> list[ScanFinding]:
    rows = conn.execute(
        "SELECT id, doc_id, direction, detector, kind, token, line, confidence, masked_preview"
        " FROM scan_findings WHERE doc_id = ? AND direction = 'upload' ORDER BY created_at, rowid",
        (doc_id,)).fetchall()
    return [ScanFinding(**dict(r)) for r in rows]


def ingest(conn: sqlite3.Connection, shield: Shield, filename: str, data: bytes,
           trust: Trust, mime: str | None = None) -> IngestResult:
    if len(data) > MAX_BYTES:
        raise TooLarge(f"file is {len(data)} bytes; the limit is {MAX_BYTES}")

    sha = hashlib.sha256(data).hexdigest()
    existing = conn.execute("SELECT * FROM docs WHERE sha256 = ? ORDER BY created_at LIMIT 1", (sha,)).fetchone()
    if existing is not None:
        doc = _doc_from_row(existing)
        return IngestResult(doc, _stored_findings(conn, doc.id), created=False)

    units, warnings = parse(filename, data)
    doc_id = f"doc_{ULID()}"
    scan = shield.scan_upload([u.text for u in units], doc_id)  # BEFORE indexing
    status = "quarantined" if scan.quarantine else "indexed"
    doc = Doc(id=doc_id, filename=filename, mime=mime or mimetypes.guess_type(filename)[0], sha256=sha,
              trust=trust, status=status, size_bytes=len(data), created_at=_now())

    conn.execute(
        "INSERT INTO docs (id, filename, mime, sha256, trust, status, size_bytes, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (doc.id, doc.filename, doc.mime, doc.sha256, doc.trust, doc.status, doc.size_bytes, doc.created_at))
    if not scan.quarantine:
        ord_ = 0
        for unit, redacted in zip(units, scan.units):
            # CSV rows are never split; everything else goes through the splitter.
            pieces = [redacted.strip()] if "row" in unit.meta else split_text(redacted)
            for piece in filter(None, pieces):
                cur = conn.execute("INSERT INTO chunks (doc_id, ord, text, meta) VALUES (?, ?, ?, ?)",
                                   (doc.id, ord_, piece, json.dumps(unit.meta)))
                conn.execute("INSERT INTO chunks_fts (rowid, text) VALUES (?, ?)", (cur.lastrowid, piece))
                ord_ += 1
    conn.commit()
    for w in warnings:
        log.warning("%s: %s", filename, w)
    return IngestResult(doc, scan.findings, created=True, warnings=warnings)
