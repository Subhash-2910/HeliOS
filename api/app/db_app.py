"""SQLite app store (data/helios.sqlite). DDL is HELIOS_MASTER.md section 4.1."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import settings

DDL = """
PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS docs (
  id TEXT PRIMARY KEY, filename TEXT NOT NULL, mime TEXT, sha256 TEXT NOT NULL,
  trust TEXT NOT NULL CHECK (trust IN ('trusted','untrusted')),
  status TEXT NOT NULL CHECK (status IN ('indexed','quarantined')),
  size_bytes INTEGER, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY, doc_id TEXT NOT NULL REFERENCES docs(id),
  ord INTEGER NOT NULL, text TEXT NOT NULL, meta TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, content='chunks', content_rowid='id',
  tokenize='porter unicode61');  -- porter: 'duplicates' matches 'duplicate'
CREATE TABLE IF NOT EXISTS scan_findings (
  id TEXT PRIMARY KEY, doc_id TEXT, llm_call_id TEXT,
  direction TEXT NOT NULL CHECK (direction IN ('upload','outbound')),
  detector TEXT NOT NULL, kind TEXT NOT NULL, token TEXT NOT NULL,
  line INTEGER, start INTEGER, "end" INTEGER, confidence TEXT, masked_preview TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS vault (
  scope_id TEXT NOT NULL, token TEXT NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL,
  PRIMARY KEY (scope_id, token));
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY, title TEXT, mode TEXT NOT NULL CHECK (mode IN ('live','replay','simulated')),
  tainted INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS session_steps (
  id INTEGER PRIMARY KEY, session_id TEXT REFERENCES sessions(id), ord INTEGER,
  kind TEXT, payload TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS taint_events (
  id TEXT PRIMARY KEY, session_id TEXT REFERENCES sessions(id),
  source_type TEXT, source_ref TEXT, doc_id TEXT, chunk_id INTEGER, reason TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS proposals (
  id TEXT PRIMARY KEY, session_id TEXT, parent_id TEXT,
  origin TEXT NOT NULL CHECK (origin IN ('agent','helios_rule','workflow','user','suite')),
  tainted INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL CHECK (kind IN ('sql','report')),
  sql TEXT NOT NULL, params TEXT NOT NULL DEFAULT '[]', rationale TEXT,
  status TEXT NOT NULL CHECK (status IN
    ('proposed','auto_approved','review','frozen','blocked','approved','executed','killed','expired','failed')),
  report TEXT, risk TEXT, action_hash TEXT, expires_at TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS user_keys (id TEXT PRIMARY KEY, label TEXT, public_key TEXT NOT NULL UNIQUE, created_at TEXT);
CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY, proposal_id TEXT REFERENCES proposals(id), action_hash TEXT NOT NULL,
  key_id TEXT REFERENCES user_keys(id), signature TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK (outcome IN ('accepted','bad_signature','expired','stale_state','hard_policy')),
  detail TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS executions (
  id TEXT PRIMARY KEY, proposal_id TEXT REFERENCES proposals(id), approval_id TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending','committed','failed','undone')),
  rows_affected TEXT, duration_ms INTEGER, error TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS undo_log (
  id INTEGER PRIMARY KEY, execution_id TEXT REFERENCES executions(id), seq INTEGER NOT NULL,
  table_name TEXT NOT NULL, op TEXT NOT NULL CHECK (op IN ('delete','update','insert')),
  pk TEXT NOT NULL, before TEXT, after TEXT);
CREATE TABLE IF NOT EXISTS workflows (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, intent_key TEXT NOT NULL UNIQUE, version INTEGER NOT NULL,
  template_sql TEXT NOT NULL, param_schema TEXT NOT NULL, envelope TEXT NOT NULL,
  schema_hash TEXT NOT NULL, source_proposal_id TEXT, first_run TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS workflow_runs (
  id TEXT PRIMARY KEY, workflow_id TEXT REFERENCES workflows(id), params TEXT,
  llm_calls INTEGER, cost_inr REAL, duration_ms INTEGER, row_count INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS llm_calls (
  id TEXT PRIMARY KEY, session_id TEXT, provider TEXT, model TEXT,
  input_tokens INTEGER, output_tokens INTEGER, cost_inr REAL, duration_ms INTEGER,
  payload_redacted TEXT, tokens_used TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS policy (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, actor TEXT NOT NULL,
  event TEXT NOT NULL, ref_id TEXT, payload TEXT NOT NULL,
  prev_hash TEXT NOT NULL, entry_hash TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
  BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
  BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;

CREATE TABLE IF NOT EXISTS gate_sessions (
  session_ref TEXT PRIMARY KEY, agent_kind TEXT NOT NULL, agent_name TEXT NOT NULL,
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  eye_session_id TEXT);  -- the sessions row used when SQL goes to the Eye
CREATE TABLE IF NOT EXISTS gate_labels (
  id TEXT PRIMARY KEY, session_ref TEXT NOT NULL,
  label TEXT NOT NULL CHECK (label IN ('untrusted_in','sensitive_in')),
  ref TEXT NOT NULL, action_id TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS gate_labels_session ON gate_labels (session_ref);
CREATE TABLE IF NOT EXISTS gate_actions (
  id TEXT PRIMARY KEY, session_ref TEXT NOT NULL, request TEXT NOT NULL, verdict TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('allowed','held','approved','denied','blocked','expired')),
  action_hash TEXT, expires_at TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS gate_actions_session ON gate_actions (session_ref, created_at);
CREATE TABLE IF NOT EXISTS mcp_tool_pins (
  server TEXT NOT NULL, tool TEXT NOT NULL, sha256 TEXT NOT NULL, approved_at TEXT NOT NULL,
  role TEXT CHECK (role IN ('read','write','egress')),
  visibility TEXT CHECK (visibility IN ('public','private')),
  untrusted_output INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (server, tool));
CREATE TABLE IF NOT EXISTS mcp_tool_flags (
  server TEXT NOT NULL, tool TEXT NOT NULL, flag TEXT NOT NULL CHECK (flag IN ('poisoned','changed')),
  PRIMARY KEY (server, tool));
CREATE TABLE IF NOT EXISTS gate_rules (
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  target TEXT NOT NULL CHECK (target IN ('command','path','domain','tool')),
  pattern TEXT NOT NULL, decision TEXT NOT NULL CHECK (decision IN ('hold','block')),
  reason TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
  source TEXT NOT NULL CHECK (source IN ('form','file')), created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS gate_rules_enabled ON gate_rules (enabled, created_at);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or settings.app_db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(path: Path | None = None) -> sqlite3.Connection:
    conn = connect(path)
    conn.executescript(DDL)
    conn.commit()
    return conn
