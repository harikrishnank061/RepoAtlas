"""SQLite connections, transactional writes, and schema initialization."""

import sqlite3
from contextlib import contextmanager

from .config import DATA

DB = DATA / "repoatlas.db"


@contextmanager
def database():
    connection = sqlite3.connect(DB, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS repos (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, origin TEXT, revision TEXT,
          created_at TEXT, file_count INTEGER, chunk_count INTEGER,
          skipped INTEGER, embedding_model TEXT);
        CREATE TABLE IF NOT EXISTS files (
          repo_id TEXT REFERENCES repos(id) ON DELETE CASCADE,
          path TEXT, content TEXT, PRIMARY KEY(repo_id,path));
        CREATE TABLE IF NOT EXISTS chunks (
          id INTEGER PRIMARY KEY, repo_id TEXT REFERENCES repos(id) ON DELETE CASCADE,
          path TEXT, start_line INTEGER, end_line INTEGER, symbol TEXT,
          content TEXT, embedding TEXT);
        CREATE INDEX IF NOT EXISTS chunks_repo ON chunks(repo_id);
        CREATE TABLE IF NOT EXISTS edges (
          repo_id TEXT REFERENCES repos(id) ON DELETE CASCADE, source TEXT, target TEXT);
        CREATE TABLE IF NOT EXISTS queries (
          id TEXT PRIMARY KEY, repo_id TEXT REFERENCES repos(id) ON DELETE CASCADE,
          question TEXT, result TEXT, created_at TEXT);
        """)
