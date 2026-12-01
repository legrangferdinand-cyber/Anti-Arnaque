"""Stockage SQLite des signalements anonymisés (jamais de message en clair)."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from flask import Flask, current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    message_hash TEXT    NOT NULL,
    score        REAL    NOT NULL,
    reason       TEXT    NOT NULL DEFAULT '',
    timestamp    INTEGER NOT NULL,
    received_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reports_hash ON reports(message_hash);
CREATE INDEX IF NOT EXISTS idx_reports_received_at ON reports(received_at);
"""


def _connect(database_path: str) -> sqlite3.Connection:
    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    return connection


def init_db(database_path: str) -> None:
    connection = _connect(database_path)
    try:
        connection.executescript(SCHEMA)
        connection.commit()
    finally:
        connection.close()


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = _connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
    init_db(app.config["DATABASE_PATH"])


def insert_report(
    message_hash: str, score: float, reason: str, timestamp: int
) -> int:
    connection = get_db()
    cursor = connection.execute(
        """
        INSERT INTO reports (message_hash, score, reason, timestamp, received_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (message_hash, score, reason, timestamp, int(time.time() * 1000)),
    )
    connection.commit()
    return int(cursor.lastrowid)


def report_stats() -> dict:
    row = get_db().execute(
        """
        SELECT COUNT(*)                 AS total,
               COUNT(DISTINCT message_hash) AS unique_hashes,
               AVG(score)               AS average_score,
               MAX(received_at)         AS last_received_at
        FROM reports
        """
    ).fetchone()
    return {
        "total": int(row["total"]),
        "unique_hashes": int(row["unique_hashes"]),
        "average_score": (
            round(float(row["average_score"]), 4)
            if row["average_score"] is not None
            else None
        ),
        "last_received_at": row["last_received_at"],
    }
