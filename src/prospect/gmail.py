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
    thread_id: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "mode": self.mode,
            "created_at": self.created_at,
            "thread_id": self.thread_id,
        }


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

    def create_draft(
        self,
        subject: str,
        body: str,
        to: str = "",
        thread_id: str = "",
        draft_id: str = "",
    ) -> DraftReceipt:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if self.service is not None:
            msg = EmailMessage()
            if to:
                msg["To"] = to
            msg["Subject"] = subject
            msg.set_content(body)
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
            message: dict = {"raw": raw}
            if thread_id:
                message["threadId"] = thread_id
            created = (
                self.service.users()
                .drafts()
                .create(userId="me", body={"message": message})
                .execute()
            )
            return DraftReceipt(
                id=created["id"],
                mode="gmail",
                created_at=now,
                thread_id=(created.get("message") or {}).get("threadId", thread_id),
            )

        local_id = f"local-{uuid.uuid4().hex[:12]}"
        record = {
            "id": local_id,
            "mode": "local_outbox",
            "to": to,
            "subject": subject,
            "body": body,
            "created_at": now,
            "thread_id": thread_id,
            "prospect_draft_id": draft_id,
            "note": "Demo mode: no Google credentials. This is a Gmail draft payload, not a sent message.",
        }
        (self.outbox / f"{local_id}.json").write_text(json.dumps(record, indent=2))
        return DraftReceipt(id=local_id, mode="local_outbox", created_at=now, thread_id=thread_id)

    def list_drafts(self) -> list[dict]:
        if self.service is not None:
            response = (
                self.service.users()
                .drafts()
                .list(userId="me", maxResults=50)
                .execute()
            )
            return response.get("drafts", [])
        out = []
        for path in sorted(self.outbox.glob("local-*.json")):
            out.append(json.loads(path.read_text()))
        return out

    # ------------------------------------------------------------- read threads
    def get_thread(self, thread_id: str) -> dict:
        """Read one tracked thread, including every message body."""
        if self.service is None:
            return {
                "id": thread_id,
                "mode": "local_outbox",
                "messages": [],
                "note": "No Gmail credentials; connect Google OAuth to read replies.",
            }
        thread = (
            self.service.users()
            .threads()
            .get(userId="me", id=thread_id, format="full")
            .execute()
        )
        messages = []
        for message in thread.get("messages", []):
            messages.append(self._parse_message(message))
        return {"id": thread_id, "mode": "gmail", "messages": messages}

    def list_messages(self, query: str, max_results: int = 20) -> list[dict]:
        if self.service is None:
            return []
        response = (
            self.service.users()
            .messages()
            .list(userId="me", q=query, maxResults=max_results)
            .execute()
        )
        out = []
        for item in response.get("messages", []):
            message = (
                self.service.users()
                .messages()
                .get(userId="me", id=item["id"], format="full")
                .execute()
            )
            out.append(self._parse_message(message))
        return out

    @staticmethod
    def _parse_message(message: dict) -> dict:
        headers = {
            h.get("name", "").lower(): h.get("value", "")
            for h in (message.get("payload") or {}).get("headers", [])
        }
        return {
            "id": message.get("id"),
            "thread_id": message.get("threadId"),
            "label_ids": message.get("labelIds", []),
            "from": headers.get("from", ""),
            "to": headers.get("to", ""),
            "subject": headers.get("subject", ""),
            "date": headers.get("date", ""),
            "snippet": message.get("snippet", ""),
            "body": GmailClient._body_text(message.get("payload") or {}),
        }

    @staticmethod
    def _body_text(payload: dict) -> str:
        data = (payload.get("body") or {}).get("data")
        if data:
            try:
                return base64.urlsafe_b64decode(data.encode()).decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                return ""
        parts = []
        for part in payload.get("parts", []) or []:
            parts.append(GmailClient._body_text(part))
        return "\n".join(p for p in parts if p).strip()

    @property
    def mode(self) -> str:
        return "gmail" if self.service is not None else "local_outbox"
