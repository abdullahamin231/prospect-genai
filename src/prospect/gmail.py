"""F6: save an approved draft to Gmail - never send.

In production this uses the Gmail API with the least-privilege ``gmail.compose``
scope. In the demo and in CI no Google credentials exist, so the same interface
writes to a local outbox and labels the receipt ``local_outbox``. There is no
send method anywhere in this class, by design.
"""

from __future__ import annotations

import base64
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from . import config


@dataclass
class DraftReceipt:
    id: str
    mode: str
    created_at: str

    def to_dict(self) -> dict:
        return {"id": self.id, "mode": self.mode, "created_at": self.created_at}


class GmailClient:
    def __init__(self, credentials_path: str | None = None, outbox: Path | None = None):
        self.credentials_path = credentials_path or os.getenv("PROSPECT_GMAIL_CREDENTIALS")
        self.outbox = Path(outbox or config.OUTBOX)
        self.outbox.mkdir(parents=True, exist_ok=True)
        self.service = None
        if self.credentials_path and Path(self.credentials_path).exists():
            self.service = self._build_service(Path(self.credentials_path))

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
                "Gmail OAuth token missing. Run scripts/gmail_oauth.py once, or use local outbox mode."
            )
        return build("gmail", "v1", credentials=creds, cache_discovery=False)

    def create_draft(self, subject: str, body: str, to: str = "") -> DraftReceipt:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if self.service is not None:
            msg = EmailMessage()
            msg["To"] = to
            msg["Subject"] = subject
            msg.set_content(body)
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
            created = (
                self.service.users()
                .drafts()
                .create(userId="me", body={"message": {"raw": raw}})
                .execute()
            )
            return DraftReceipt(id=created["id"], mode="gmail", created_at=now)

        draft_id = f"local-{uuid.uuid4().hex[:12]}"
        record = {
            "id": draft_id,
            "mode": "local_outbox",
            "to": to,
            "subject": subject,
            "body": body,
            "created_at": now,
            "note": "Demo mode: no Google credentials. This is a Gmail draft payload, not a sent message.",
        }
        (self.outbox / f"{draft_id}.json").write_text(json.dumps(record, indent=2))
        return DraftReceipt(id=draft_id, mode="local_outbox", created_at=now)

    def list_drafts(self) -> list[dict]:
        out = []
        for path in sorted(self.outbox.glob("local-*.json")):
            out.append(json.loads(path.read_text()))
        return out

    @property
    def mode(self) -> str:
        return "gmail" if self.service is not None else "local_outbox"
