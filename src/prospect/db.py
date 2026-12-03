"""SQLite persistence for the demo (Postgres/pgvector is the deployment target).

The schema mirrors the proposal: profiles, targets, shortlists, explanations,
drafts and an audit log. JSON columns keep the demo dependency-free while the
same repository interface can be moved to SQLAlchemy/Postgres for Assignment 4.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, email TEXT, name TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS profiles (
  id TEXT PRIMARY KEY, user_id TEXT, filename TEXT, cv_text TEXT,
  data TEXT, confirmed INTEGER DEFAULT 0, meta TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS targets (
  id TEXT PRIMARY KEY, profile_id TEXT, data TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS shortlists (
  id TEXT PRIMARY KEY, profile_id TEXT, professor_id TEXT, rank INTEGER,
  score REAL, fit REAL, recency REAL, activity REAL, professor TEXT,
  method TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS explanations (
  id TEXT PRIMARY KEY, shortlist_id TEXT, text TEXT, citations TEXT,
  verified INTEGER, unsupported TEXT, latency_ms REAL, cost_usd REAL, created_at TEXT
);
CREATE TABLE IF NOT EXISTS drafts (
  id TEXT PRIMARY KEY, shortlist_id TEXT, subject TEXT, body TEXT, claims TEXT,
  unsupported INTEGER, verified INTEGER, mode TEXT, word_count INTEGER,
  gmail_id TEXT, gmail_mode TEXT, latency_ms REAL, cost_usd REAL, created_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, draft_id TEXT, kind TEXT, detail TEXT, created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_shortlist_profile ON shortlists(profile_id);
CREATE INDEX IF NOT EXISTS idx_draft_shortlist ON drafts(shortlist_id);
"""


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Repository:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or config.DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()
        self.ensure_demo_user()

    def ensure_demo_user(self) -> str:
        row = self.conn.execute("SELECT id FROM users LIMIT 1").fetchone()
        if row:
            return row["id"]
        uid = _id("us")
        with self._lock:
            self.conn.execute(
                "INSERT INTO users (id,email,name,created_at) VALUES (?,?,?,?)",
                (uid, "demo@prospect.local", "Demo Student", _now()),
            )
            self.conn.commit()
        return uid

    def _execute(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    # ------------------------------------------------------------------ profiles
    def create_profile(
        self, user_id: str, filename: str, cv_text: str, data: dict, meta: dict
    ) -> str:
        pid = _id("pr")
        self._execute(
            "INSERT INTO profiles (id,user_id,filename,cv_text,data,confirmed,meta,created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (pid, user_id, filename, cv_text, json.dumps(data), 0, json.dumps(meta), _now()),
        )
        return pid

    def get_profile(self, pid: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()
        return self._profile_row(row) if row else None

    def _profile_row(self, row: sqlite3.Row) -> dict:
        d = dict(row)
        d["data"] = json.loads(d["data"] or "{}")
        d["meta"] = json.loads(d["meta"] or "{}")
        d["confirmed"] = bool(d["confirmed"])
        return d

    def update_profile(self, pid: str, data: dict, confirmed: bool = True) -> None:
        self._execute(
            "UPDATE profiles SET data=?, confirmed=? WHERE id=?",
            (json.dumps(data), int(confirmed), pid),
        )

    def delete_profile(self, pid: str) -> dict[str, int]:
        """Delete a profile and all dependent rows (Requirement R8: delete-my-data)."""
        with self._lock:
            shortlist_ids = [
                r["id"]
                for r in self.conn.execute(
                    "SELECT id FROM shortlists WHERE profile_id=?", (pid,)
                ).fetchall()
            ]
            draft_ids: list[str] = []
            if shortlist_ids:
                placeholders = ",".join("?" for _ in shortlist_ids)
                draft_ids = [
                    r["id"]
                    for r in self.conn.execute(
                        f"SELECT id FROM drafts WHERE shortlist_id IN ({placeholders})",
                        tuple(shortlist_ids),
                    ).fetchall()
                ]
            counts = {"events": 0, "drafts": 0, "explanations": 0, "shortlists": 0, "targets": 0, "profiles": 0}
            if draft_ids:
                ph = ",".join("?" for _ in draft_ids)
                counts["events"] = self.conn.execute(
                    f"DELETE FROM events WHERE draft_id IN ({ph})", tuple(draft_ids)
                ).rowcount
                counts["drafts"] = self.conn.execute(
                    f"DELETE FROM drafts WHERE id IN ({ph})", tuple(draft_ids)
                ).rowcount
            if shortlist_ids:
                ph = ",".join("?" for _ in shortlist_ids)
                counts["explanations"] = self.conn.execute(
                    f"DELETE FROM explanations WHERE shortlist_id IN ({ph})", tuple(shortlist_ids)
                ).rowcount
            counts["shortlists"] = self.conn.execute(
                "DELETE FROM shortlists WHERE profile_id=?", (pid,)
            ).rowcount
            counts["targets"] = self.conn.execute(
                "DELETE FROM targets WHERE profile_id=?", (pid,)
            ).rowcount
            counts["profiles"] = self.conn.execute(
                "DELETE FROM profiles WHERE id=?", (pid,)
            ).rowcount
            self.conn.commit()
            return counts

    # ------------------------------------------------------------------- targets
    def save_targets(self, profile_id: str, data: dict) -> str:
        self._execute("DELETE FROM targets WHERE profile_id=?", (profile_id,))
        tid = _id("tg")
        self._execute(
            "INSERT INTO targets (id,profile_id,data,created_at) VALUES (?,?,?,?)",
            (tid, profile_id, json.dumps(data), _now()),
        )
        return tid

    def get_targets(self, profile_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM targets WHERE profile_id=? ORDER BY created_at DESC LIMIT 1",
            (profile_id,),
        ).fetchone()
        return json.loads(row["data"]) if row else None

    # ----------------------------------------------------------------- shortlist
    def replace_shortlist(self, profile_id: str, items: list[dict], method: str) -> None:
        with self._lock:
            self.conn.execute("DELETE FROM shortlists WHERE profile_id=?", (profile_id,))
            for i, item in enumerate(items):
                self.conn.execute(
                    "INSERT INTO shortlists (id,profile_id,professor_id,rank,score,fit,recency,"
                    "activity,professor,method,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        _id("sl"),
                        profile_id,
                        item["professor"]["id"],
                        i + 1,
                        item["score"],
                        item["fit"],
                        item["recency"],
                        item["activity"],
                        json.dumps(item["professor"]),
                        method,
                        _now(),
                    ),
                )
            self.conn.commit()

    def get_shortlist(self, profile_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM shortlists WHERE profile_id=? ORDER BY rank", (profile_id,)
        ).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["professor"] = json.loads(d["professor"])
            out.append(d)
        return out

    def get_shortlist_item(self, shortlist_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM shortlists WHERE id=?", (shortlist_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["professor"] = json.loads(d["professor"])
        return d

    # --------------------------------------------------------------- explanations
    def save_explanation(self, shortlist_id: str, exp: dict) -> str:
        self._execute("DELETE FROM explanations WHERE shortlist_id=?", (shortlist_id,))
        eid = _id("ex")
        self._execute(
            "INSERT INTO explanations (id,shortlist_id,text,citations,verified,unsupported,"
            "latency_ms,cost_usd,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                eid,
                shortlist_id,
                exp["text"],
                json.dumps(exp.get("citations", [])),
                int(exp.get("verified", False)),
                json.dumps(exp.get("unsupported_sentences", [])),
                exp.get("latency_ms", 0.0),
                exp.get("cost_usd", 0.0),
                _now(),
            ),
        )
        return eid

    def get_explanation(self, shortlist_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM explanations WHERE shortlist_id=?", (shortlist_id,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["citations"] = json.loads(d["citations"] or "[]")
        d["unsupported"] = json.loads(d["unsupported"] or "[]")
        d["verified"] = bool(d["verified"])
        return d

    # --------------------------------------------------------------------- drafts
    def save_draft(self, shortlist_id: str, draft: dict, receipt: dict | None = None) -> str:
        did = _id("dr")
        self._execute(
            "INSERT INTO drafts (id,shortlist_id,subject,body,claims,unsupported,verified,mode,"
            "word_count,gmail_id,gmail_mode,latency_ms,cost_usd,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                did,
                shortlist_id,
                draft["subject"],
                draft["body"],
                json.dumps(draft.get("claims", [])),
                draft.get("unsupported", 0),
                int(draft.get("verified", False)),
                draft.get("mode", "rag_verified"),
                draft.get("word_count", 0),
                (receipt or {}).get("id"),
                (receipt or {}).get("mode"),
                draft.get("latency_ms", 0.0),
                draft.get("cost_usd", 0.0),
                _now(),
            ),
        )
        if receipt:
            self.log_event(did, "gmail_draft_created", receipt)
        return did

    def get_draft(self, did: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM drafts WHERE id=?", (did,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["claims"] = json.loads(d["claims"] or "[]")
        d["verified"] = bool(d["verified"])
        return d

    def drafts_for_profile(self, profile_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT d.*, s.professor FROM drafts d JOIN shortlists s ON d.shortlist_id=s.id "
            "WHERE s.profile_id=? ORDER BY d.created_at DESC",
            (profile_id,),
        ).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["claims"] = json.loads(d["claims"] or "[]")
            d["professor"] = json.loads(d["professor"])
            out.append(d)
        return out

    # --------------------------------------------------------------------- events
    def log_event(self, draft_id: str | None, kind: str, detail: Any) -> None:
        self._execute(
            "INSERT INTO events (id,draft_id,kind,detail,created_at) VALUES (?,?,?,?,?)",
            (_id("ev"), draft_id, kind, json.dumps(detail), _now()),
        )

    def events(self, limit: int = 100) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM events ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_repository(path: Path | None = None):
    """Select PostgreSQL + pgvector when DATABASE_URL is configured, else SQLite."""
    import os

    dsn = os.getenv("DATABASE_URL", "").strip()
    if dsn.startswith("postgresql://") or dsn.startswith("postgres://"):
        from .db_postgres import PostgresRepository

        return PostgresRepository(dsn)
    return Repository(path)
