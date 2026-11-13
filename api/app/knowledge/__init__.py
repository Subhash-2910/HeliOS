"""Knowledge ingestion and retrieval (spec 5.1).

Public API:
    ingest(conn, shield, filename, data, trust, mime=None) -> IngestResult
    search(conn, q, k=5)                                   -> list[Hit]
"""

from app.knowledge.ingest import IngestResult, TooLarge, UnsupportedFile, ingest
from app.knowledge.search import Hit, search

__all__ = ["ingest", "search", "IngestResult", "Hit", "TooLarge", "UnsupportedFile"]
