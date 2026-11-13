"""Token vault: original values behind <LABEL_nn> tokens. Local SQLite; never leaves the machine."""

from __future__ import annotations

import sqlite3


class Vault:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get_or_create(self, scope_id: str, label: str, value: str) -> str:
        """Same value in the same scope -> same token. Numbering is per label per scope."""
        row = self.conn.execute(
            "SELECT token FROM vault WHERE scope_id = ? AND kind = ? AND value = ?",
            (scope_id, label, value)).fetchone()
        if row:
            return row[0]
        (n,) = self.conn.execute(
            "SELECT count(*) FROM vault WHERE scope_id = ? AND kind = ?", (scope_id, label)).fetchone()
        token = f"<{label}_{n + 1:02d}>"
        self.conn.execute("INSERT INTO vault (scope_id, token, kind, value) VALUES (?, ?, ?, ?)",
                          (scope_id, token, label, value))
        return token

    def lookup(self, scope_id: str, token: str) -> str | None:
        row = self.conn.execute("SELECT value FROM vault WHERE scope_id = ? AND token = ?",
                                (scope_id, token)).fetchone()
        return row[0] if row else None

    def is_known_secret_value(self, value: str) -> bool:
        """True if this exact value was ever vaulted as a SECRET in any scope."""
        return self.conn.execute("SELECT 1 FROM vault WHERE kind = 'SECRET' AND value = ? LIMIT 1",
                                 (value,)).fetchone() is not None
