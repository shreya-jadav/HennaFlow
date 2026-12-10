"""SQLite storage for HennaFlow: schema, connections and default settings."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).with_name("hennaflow.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS inquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    status TEXT NOT NULL,
    raw_message TEXT,
    channel TEXT,                -- Instagram DM, WhatsApp, Text, ...
    customer_name TEXT,
    contact TEXT,
    event_type TEXT,
    event_date TEXT,             -- YYYY-MM-DD, America/Chicago
    event_date_as_written TEXT,  -- what the customer wrote, e.g. 'December 19'
    event_month INTEGER,         -- known month when the year is not yet confirmed
    event_day INTEGER,           -- known day when the year is not yet confirmed
    start_time TEXT,             -- HH:MM
    end_time TEXT,               -- HH:MM
    duration_minutes INTEGER,
    location TEXT,
    guests_or_designs INTEGER,
    preferred_complexity TEXT,
    inspiration_text TEXT,
    image BLOB,
    image_type TEXT,
    special_requests TEXT,
    preferred_pricing_method TEXT NOT NULL DEFAULT 'per_design',
    customer_budget_cents INTEGER,
    notes TEXT,
    travel_minutes INTEGER NOT NULL DEFAULT 0,
    extraction_source TEXT NOT NULL DEFAULT 'manual',  -- 'ai' | 'manual'
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inquiry_id INTEGER NOT NULL REFERENCES inquiries(id),
    version INTEGER NOT NULL,
    pricing_method TEXT NOT NULL,
    lines TEXT NOT NULL,         -- JSON
    hourly_rate_cents INTEGER,
    duration_minutes INTEGER,
    subtotal_cents INTEGER NOT NULL,
    travel_fee_cents INTEGER NOT NULL,
    discount_cents INTEGER NOT NULL,
    discount_reason TEXT,
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    fingerprint TEXT NOT NULL,
    change_reason TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (inquiry_id, version)
);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inquiry_id INTEGER NOT NULL REFERENCES inquiries(id),
    quote_version INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('artist_approval', 'customer_acceptance')),
    recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS availability_blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    block_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    label TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    inquiry_id INTEGER,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,         -- 'system' | 'artist' | 'ai'
    outcome TEXT NOT NULL,       -- 'ok' | 'blocked' | 'error'
    detail TEXT                  -- JSON
);

CREATE TABLE IF NOT EXISTS api_usage (
    day TEXT PRIMARY KEY,        -- YYYY-MM-DD (America/Chicago)
    calls INTEGER NOT NULL DEFAULT 0
);
"""

# Starting prices are the artist's confirmed rates. Everything else is a
# conservative default the artist can change on the Controls screen.
DEFAULT_SETTINGS = {
    "automation_enabled": "1",
    "price_mini_cents": "1200",
    "price_small_cents": "1500",
    "price_medium_cents": "2000",
    "price_large_cents": "3000",
    "prep_buffer_minutes": "0",
    "daily_ai_limit": "50",        # application-wide extraction calls per day
    "session_ai_limit": "10",      # extraction calls per browser session
    "business_name": "Henna by Shreya",
}


def get_db_path() -> Path:
    return Path(os.environ.get("HENNAFLOW_DB", DEFAULT_DB_PATH))


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """Open a connection in autocommit mode; workflow code opens explicit transactions."""
    conn = sqlite3.connect(str(path or get_db_path()), timeout=10, isolation_level=None,
                           check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


# Columns added after the first release; existing databases get them on startup.
MIGRATIONS = {"inquiries": {"channel": "TEXT", "event_month": "INTEGER", "event_day": "INTEGER"}}


def _migrate(conn: sqlite3.Connection) -> None:
    for table, cols in MIGRATIONS.items():
        existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col, typ in cols.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    _migrate(conn)
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))


def wipe_all(conn: sqlite3.Connection) -> None:
    """Delete every record and restore default settings (demo reset only)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        for table in ("approvals", "quotes", "inquiries", "availability_blocks",
                      "audit_log", "api_usage", "settings"):
            conn.execute(f"DELETE FROM {table}")
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute("INSERT INTO settings(key, value) VALUES (?, ?)", (k, v))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
