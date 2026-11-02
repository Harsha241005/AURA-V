"""SQLite store shared by the CV pipeline, MCP tools, agents and the Streamlit UI."""
import json
import sqlite3
import time
from contextlib import contextmanager

from core.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    source      TEXT NOT NULL,
    frame_idx   INTEGER NOT NULL,
    cls         TEXT NOT NULL,
    conf        REAL NOT NULL,
    track_id    INTEGER,
    bbox        TEXT NOT NULL,
    evidence    TEXT,
    incident_id INTEGER
);
CREATE TABLE IF NOT EXISTS incidents (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    type        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',
    source      TEXT NOT NULL,
    opened_ts   REAL NOT NULL,
    closed_ts   REAL,
    first_frame INTEGER,
    last_frame  INTEGER,
    peak_conf   REAL,
    signals     TEXT,
    team        TEXT,
    severity    TEXT,
    report      TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL,
    ts          REAL NOT NULL,
    sender      TEXT NOT NULL,
    receiver    TEXT NOT NULL,
    kind        TEXT NOT NULL,
    content     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_calls (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    tool        TEXT NOT NULL,
    args        TEXT,
    result_size INTEGER
);
CREATE TABLE IF NOT EXISTS alerts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL,
    ts          REAL NOT NULL,
    level       TEXT NOT NULL,
    channel     TEXT NOT NULL,
    text        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_usage (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    ts                REAL NOT NULL,
    process           TEXT,
    provider          TEXT,
    model             TEXT,
    kind              TEXT,
    latency_s         REAL,
    prompt_tokens     INTEGER,
    completion_tokens INTEGER
);
CREATE INDEX IF NOT EXISTS idx_events_incident ON events(incident_id);
CREATE INDEX IF NOT EXISTS idx_messages_incident ON messages(incident_id);
"""


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(llm_usage)")}
        if "incident_id" not in cols:  # v2.1: tag every model call with the incident it serves
            conn.execute("ALTER TABLE llm_usage ADD COLUMN incident_id INTEGER")


def rows(sql, params=()):
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def execute(sql, params=()):
    with connect() as conn:
        return conn.execute(sql, params).lastrowid


def executemany(sql, seq):
    with connect() as conn:
        conn.executemany(sql, seq)


def log_message(incident_id, sender, receiver, kind, content):
    """Store one A2A-format message so the UI can replay the agent conversation."""
    return execute(
        "INSERT INTO messages (incident_id, ts, sender, receiver, kind, content) VALUES (?,?,?,?,?,?)",
        (incident_id, time.time(), sender, receiver, kind, json.dumps(content)),
    )


def log_tool_call(tool, args, result):
    execute(
        "INSERT INTO tool_calls (ts, tool, args, result_size) VALUES (?,?,?,?)",
        (time.time(), tool, json.dumps(args, default=str), len(json.dumps(result, default=str))),
    )


init_db()
