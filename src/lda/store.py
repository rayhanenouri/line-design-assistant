"""SQLite persistence: one line per engineer session, proposals, audit log and user-test results.

SQLite is enough for a single-instance prototype (ADR 0003): no server to run, one file to back up,
transactions so a proposal can never be decided twice.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from .model import Line, sample_line

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, line TEXT NOT NULL, history TEXT NOT NULL,
    version INTEGER NOT NULL, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS proposals (
    id TEXT PRIMARY KEY, session TEXT NOT NULL, version INTEGER NOT NULL, message TEXT NOT NULL,
    steps TEXT NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL, t TEXT NOT NULL,
    event TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usertests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL, t TEXT NOT NULL, data TEXT NOT NULL);
"""


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def ping(self) -> bool:
        return self.db.execute("SELECT 1").fetchone()[0] == 1

    # ---- sessions -----------------------------------------------------------
    def load(self, sid: str) -> tuple[Line, list[dict], int]:
        row = self.db.execute("SELECT * FROM sessions WHERE id = ?", (sid,)).fetchone()
        if row is None:
            line = sample_line()
            self.save(sid, line, [], 0)
            return line, [], 0
        return Line.from_dict(json.loads(row["line"])), json.loads(row["history"]), row["version"]

    def save(self, sid: str, line: Line, history: list[dict], version: int) -> None:
        self.db.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
            "line = excluded.line, history = excluded.history, version = excluded.version, "
            "updated = excluded.updated",
            (sid, json.dumps(line.to_dict(), ensure_ascii=False),
             json.dumps(history[-20:], ensure_ascii=False), version, _now()),
        )

    # ---- proposals ----------------------------------------------------------
    def add_proposal(self, pid: str, sid: str, version: int, message: str, steps: list[dict]) -> None:
        self.db.execute(
            "INSERT INTO proposals VALUES (?, ?, ?, ?, ?, 'pending', ?)",
            (pid, sid, version, message, json.dumps(steps, ensure_ascii=False), _now()),
        )

    def take_proposal(self, pid: str, sid: str, status: str) -> dict | None:
        """Mark a pending proposal as decided and return it; None if unknown or already decided."""
        cur = self.db.execute(
            "UPDATE proposals SET status = ? WHERE id = ? AND session = ? AND status = 'pending'",
            (status, pid, sid),
        )
        if cur.rowcount != 1:
            return None
        row = self.db.execute("SELECT * FROM proposals WHERE id = ?", (pid,)).fetchone()
        return {"id": pid, "version": row["version"], "message": row["message"],
                "steps": json.loads(row["steps"])}

    # ---- audit log (append only) -------------------------------------------
    def log(self, sid: str, event: str, **data) -> None:
        self.db.execute("INSERT INTO audit (session, t, event, data) VALUES (?, ?, ?, ?)",
                        (sid, _now(), event, json.dumps(data, ensure_ascii=False)))

    def audit(self, sid: str, limit: int = 200) -> list[dict]:
        rows = self.db.execute(
            "SELECT t, event, data FROM audit WHERE session = ? ORDER BY id DESC LIMIT ?", (sid, limit)
        ).fetchall()
        return [{"t": r["t"], "event": r["event"], **json.loads(r["data"])} for r in reversed(rows)]

    # ---- user tests ---------------------------------------------------------
    def add_usertest(self, sid: str, data: dict) -> None:
        self.db.execute("INSERT INTO usertests (session, t, data) VALUES (?, ?, ?)",
                        (sid, _now(), json.dumps(data, ensure_ascii=False)))

    def usertests(self) -> list[dict]:
        rows = self.db.execute("SELECT session, t, data FROM usertests ORDER BY id").fetchall()
        return [{"session": r["session"], "t": r["t"], **json.loads(r["data"])} for r in rows]
