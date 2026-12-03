"""PostgreSQL + pgvector repository adapter for production deployment (Supabase / Docker).

Implements the same core interface as ``src/prospect/db.py`` (``Repository``)
so ``get_repository()`` can switch seamlessly between SQLite (local/CI) and
PostgreSQL + pgvector (``DATABASE_URL=postgresql://...``).
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class PostgresRepository:
    """PostgreSQL + pgvector persistence matching Repository's interface."""

    def __init__(self, dsn: str | None = None):
        self.dsn = dsn or os.environ["DATABASE_URL"]
        import psycopg  # type: ignore[import-not-found]
        from psycopg.rows import dict_row  # type: ignore[import-not-found]

        self.conn = psycopg.connect(self.dsn, row_factory=dict_row, autocommit=True)
        self.ensure_demo_user()

    def ensure_demo_user(self) -> str:
        row = self.conn.execute("SELECT id FROM users LIMIT 1").fetchone()
        if row:
            return row["id"]
        uid = _id("us")
        self.conn.execute(
            "INSERT INTO users (id, email, name) VALUES (%s, %s, %s)",
            (uid, "demo@prospect.local", "Demo Student"),
        )
        return uid

    def create_profile(
        self, user_id: str, filename: str, cv_text: str, data: dict, meta: dict
    ) -> str:
        pid = _id("pr")
        self.conn.execute(
            "INSERT INTO profiles (id, user_id, filename, cv_text, data, confirmed, meta) "
            "VALUES (%s, %s, %s, %s, %s::jsonb, FALSE, %s::jsonb)",
            (pid, user_id, filename, cv_text, json.dumps(data), json.dumps(meta)),
        )
        return pid

    def get_profile(self, pid: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM profiles WHERE id=%s", (pid,)).fetchone()
        if not row:
            return None
        row["confirmed"] = bool(row["confirmed"])
        return dict(row)

    def update_profile(self, pid: str, data: dict, confirmed: bool = True) -> None:
        self.conn.execute(
            "UPDATE profiles SET data=%s::jsonb, confirmed=%s WHERE id=%s",
            (json.dumps(data), confirmed, pid),
        )

    def delete_profile(self, pid: str) -> dict[str, int]:
        cur = self.conn.execute("DELETE FROM profiles WHERE id=%s", (pid,))
        return {"profiles": cur.rowcount or 0}

    def save_targets(self, profile_id: str, data: dict) -> str:
        self.conn.execute("DELETE FROM targets WHERE profile_id=%s", (profile_id,))
        tid = _id("tg")
        self.conn.execute(
            "INSERT INTO targets (id, profile_id, data) VALUES (%s, %s, %s::jsonb)",
            (tid, profile_id, json.dumps(data)),
        )
        return tid

    def get_targets(self, profile_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT data FROM targets WHERE profile_id=%s ORDER BY created_at DESC LIMIT 1",
            (profile_id,),
        ).fetchone()
        return row["data"] if row else None

    def replace_shortlist(self, profile_id: str, items: list[dict], method: str) -> None:
        self.conn.execute("DELETE FROM shortlists WHERE profile_id=%s", (profile_id,))
        for i, item in enumerate(items):
            self.conn.execute(
                "INSERT INTO shortlists (id, profile_id, professor_id, rank, score, fit, recency, activity, professor, method) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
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
                ),
            )

    def get_shortlist(self, profile_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM shortlists WHERE profile_id=%s ORDER BY rank", (profile_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_shortlist_item(self, shortlist_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM shortlists WHERE id=%s", (shortlist_id,)).fetchone()
        return dict(row) if row else None

    def save_explanation(self, shortlist_id: str, exp: dict) -> str:
        self.conn.execute("DELETE FROM explanations WHERE shortlist_id=%s", (shortlist_id,))
        eid = _id("ex")
        self.conn.execute(
            "INSERT INTO explanations (id, shortlist_id, text, citations, verified, unsupported, latency_ms, cost_usd) "
            "VALUES (%s, %s, %s, %s::jsonb, %s, %s::jsonb, %s, %s)",
            (
                eid,
                shortlist_id,
                exp["text"],
                json.dumps(exp.get("citations", [])),
                bool(exp.get("verified", False)),
                json.dumps(exp.get("unsupported_sentences", [])),
                exp.get("latency_ms", 0.0),
                exp.get("cost_usd", 0.0),
            ),
        )
        return eid

    def get_explanation(self, shortlist_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM explanations WHERE shortlist_id=%s", (shortlist_id,)
        ).fetchone()
        return dict(row) if row else None

    def save_draft(self, shortlist_id: str, draft: dict, receipt: dict | None = None) -> str:
        did = _id("dr")
        self.conn.execute(
            "INSERT INTO drafts (id, shortlist_id, subject, body, claims, unsupported, verified, mode, word_count, gmail_id, gmail_mode, latency_ms, cost_usd) "
            "VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                did,
                shortlist_id,
                draft["subject"],
                draft["body"],
                json.dumps(draft.get("claims", [])),
                draft.get("unsupported", 0),
                bool(draft.get("verified", False)),
                draft.get("mode", "rag_verified"),
                draft.get("word_count", 0),
                (receipt or {}).get("id"),
                (receipt or {}).get("mode"),
                draft.get("latency_ms", 0.0),
                draft.get("cost_usd", 0.0),
            ),
        )
        return did

    def get_draft(self, did: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM drafts WHERE id=%s", (did,)).fetchone()
        return dict(row) if row else None

    def drafts_for_profile(self, profile_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT d.*, s.professor FROM drafts d JOIN shortlists s ON d.shortlist_id=s.id "
            "WHERE s.profile_id=%s ORDER BY d.created_at DESC",
            (profile_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def log_event(self, draft_id: str | None, kind: str, detail: Any) -> None:
        self.conn.execute(
            "INSERT INTO events (id, draft_id, kind, detail) VALUES (%s, %s, %s, %s::jsonb)",
            (_id("ev"), draft_id, kind, json.dumps(detail)),
        )

    def events(self, limit: int = 100) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM events ORDER BY created_at DESC LIMIT %s", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
