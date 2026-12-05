"""F7: Google Calendar follow-up reminders.

The student sends the email from Gmail; PROSPECT then creates a single all-day
reminder 10 days later. The client never sends mail and never changes a
calendar event without an explicit student action. Offline mode writes the
same event payload to ``data/outbox/calendar-*.json`` so the demo is testable.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config


@dataclass
class EventReceipt:
    id: str
    mode: str
    date: str
    created_at: str

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "mode": self.mode,
            "date": self.date,
            "created_at": self.created_at,
        }


class CalendarClient:
    def __init__(self, credentials_path: str | None = None, outbox: Path | None = None):
        self.credentials_path = credentials_path or os.getenv("PROSPECT_GMAIL_CREDENTIALS")
        self.outbox = Path(outbox or config.OUTBOX)
        self.outbox.mkdir(parents=True, exist_ok=True)
        self.service = None
        if self.credentials_path and Path(self.credentials_path).exists():
            try:
                self.service = self._build_service(Path(self.credentials_path))
            except Exception as exc:  # noqa: BLE001
                print(f"[calendar] real Calendar unavailable: {exc}")

    @staticmethod
    def _build_service(credentials_path: Path):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        token_path = credentials_path.with_suffix(".token.json")
        creds = None
        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path))
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_path.write_text(creds.to_json())
        if not creds or not creds.valid:
            raise RuntimeError(
                "Google OAuth token missing. Run scripts/google_oauth.py once, or use local outbox mode."
            )
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    def create_followup(
        self,
        professor_name: str,
        institution: str = "",
        draft_id: str = "",
        days: int = 10,
        start: date | None = None,
    ) -> EventReceipt:
        start = start or (datetime.now(timezone.utc).date() + timedelta(days=days))
        end = start + timedelta(days=1)
        summary = f"Follow up with Prof. {professor_name}"
        description = (
            "PROSPECT reminder: if there is no reply, send one short follow-up. "
            f"Draft id: {draft_id or 'n/a'}. Never auto-send."
        )
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if self.service is not None:
            event = (
                self.service.events()
                .insert(
                    calendarId="primary",
                    body={
                        "summary": summary,
                        "description": description,
                        "start": {"date": start.isoformat()},
                        "end": {"date": end.isoformat()},
                        "reminders": {
                            "useDefault": False,
                            "overrides": [{"method": "popup", "minutes": 9 * 60}],
                        },
                    },
                )
                .execute()
            )
            return EventReceipt(id=event["id"], mode="google_calendar", date=start.isoformat(), created_at=now)

        event_id = f"local-cal-{uuid.uuid4().hex[:12]}"
        record = {
            "id": event_id,
            "mode": "local_outbox",
            "summary": summary,
            "description": description,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "created_at": now,
            "note": "Demo mode: this is the Calendar event payload, not a real event.",
        }
        (self.outbox / f"{event_id}.json").write_text(json.dumps(record, indent=2))
        return EventReceipt(id=event_id, mode="local_outbox", date=start.isoformat(), created_at=now)

    def list_reminders(self) -> list[dict]:
        if self.service is not None:
            response = (
                self.service.events()
                .list(calendarId="primary", maxResults=50, singleEvents=True, orderBy="startTime")
                .execute()
            )
            return response.get("items", [])
        out = []
        for path in sorted(self.outbox.glob("local-cal-*.json")):
            out.append(json.loads(path.read_text()))
        return out

    @property
    def mode(self) -> str:
        return "google_calendar" if self.service is not None else "local_outbox"
