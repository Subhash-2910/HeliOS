"""BM25 retrieval over the FTS5 chunk index (spec 5.1). Quarantined docs are never returned."""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from app.schemas import KnowledgeHit

STOPWORDS = frozenset("""
a an and are as at be but by can do does for from has have how i in into is it its me my of on or
our please so that the their them then there these this those to was we were what when where which
who why will with you your
""".split())


class Hit(KnowledgeHit):
    """KnowledgeHit plus the chunk's meta (e.g. {"row": 417, "ticket_id": 4417})."""

    meta: dict[str, Any]


def terms(q: str) -> list[str]:
    seen: dict[str, None] = {}
    for t in re.findall(r"[a-z0-9]+", q.lower()):
        if t not in STOPWORDS:
            seen.setdefault(t)
    return list(seen)


def search(conn: sqlite3.Connection, q: str, k: int = 5) -> list[Hit]:
    ts = terms(q)
    if not ts or k < 1:
        return []
    match = " OR ".join(f'"{t}"' for t in ts)  # tokens are [a-z0-9]+, so quoting is always safe
    rows = conn.execute(
        "SELECT c.id, c.doc_id, d.filename, d.trust, c.text, c.meta, bm25(chunks_fts) AS s"
        " FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid JOIN docs d ON d.id = c.doc_id"
        " WHERE chunks_fts MATCH ? AND d.status = 'indexed'"
        " ORDER BY s, c.id LIMIT ?", (match, k)).fetchall()
    return [Hit(chunk_id=r["id"], doc_id=r["doc_id"], filename=r["filename"], trust=r["trust"],
                text=r["text"], score=round(-r["s"], 4), meta=json.loads(r["meta"] or "{}"))
            for r in rows]
