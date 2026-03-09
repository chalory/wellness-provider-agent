import sqlite3
import os
from contextlib import contextmanager


def _db_path() -> str:
    return os.getenv("DATABASE_URL", "sqlite:///./wellness.db").replace("sqlite:///", "")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS providers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE,
                bio TEXT DEFAULT '',
                services TEXT DEFAULT '[]',
                certifications TEXT DEFAULT '[]',
                category TEXT,
                classification_confidence REAL,
                classification_status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS classification_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider_id INTEGER NOT NULL,
                input_hash TEXT,
                model_response TEXT,
                category TEXT,
                confidence REAL,
                auto_applied INTEGER DEFAULT 0,
                tokens_used INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (provider_id) REFERENCES providers(id)
            );

            CREATE TABLE IF NOT EXISTS review_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider_id INTEGER NOT NULL UNIQUE,
                suggested_category TEXT,
                confidence REAL,
                reason TEXT,
                status TEXT DEFAULT 'pending',
                reviewed_by TEXT,
                final_category TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                resolved_at TEXT,
                FOREIGN KEY (provider_id) REFERENCES providers(id)
            );
        """)
