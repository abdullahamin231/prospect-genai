"""One-time Google OAuth for Gmail drafts + Calendar reminders.

Scopes (least privilege):
  gmail.compose   create drafts, never send
  gmail.readonly  read replies in threads PROSPECT created
  calendar.events create the 10-day follow-up reminder

Usage:
    export PROSPECT_GMAIL_CREDENTIALS=/path/to/client_secret.json
    python scripts/google_oauth.py            # opens a browser
    python scripts/google_oauth.py --console  # headless/SSH: paste a code
    python scripts/google_oauth.py --check    # verify token and scopes

The token is written next to the client secret as ``client_secret.token.json``
(or ``$PROSPECT_GOOGLE_TOKEN`` if set). Never commit either file.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.events",
]


def token_path(credentials: Path) -> Path:
    override = os.getenv("PROSPECT_GOOGLE_TOKEN")
    return Path(override) if override else credentials.with_suffix(".token.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--credentials",
        default=os.getenv("PROSPECT_GMAIL_CREDENTIALS", ""),
        help="Path to the OAuth desktop client JSON",
    )
    parser.add_argument("--console", action="store_true", help="Use console flow (headless)")
    parser.add_argument("--check", action="store_true", help="Verify the saved token")
    args = parser.parse_args()

    credentials = Path(args.credentials).expanduser() if args.credentials else None
    if not credentials or not credentials.exists():
        print(
            "Set PROSPECT_GMAIL_CREDENTIALS to the OAuth desktop client JSON downloaded "
            "from Google Cloud Console.",
            file=sys.stderr,
        )
        raise SystemExit(2)

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    path = token_path(credentials)
    creds = None
    if path.exists():
        creds = Credentials.from_authorized_user_file(str(path), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        path.write_text(creds.to_json())
    if args.check:
        if not creds or not creds.valid:
            print("No valid token. Run the OAuth flow first.", file=sys.stderr)
            raise SystemExit(1)
        print(f"Token OK: {path}")
        print("Scopes:", ", ".join(creds.scopes or []))
        return
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(credentials), SCOPES)
        if args.console:
            creds = flow.run_console()
        else:
            creds = flow.run_local_server(port=0, open_browser=True)
        path.write_text(creds.to_json())
        print(f"Saved token to {path}")
    else:
        print(f"Existing valid token at {path}")
    print("Scopes:", ", ".join(creds.scopes or []))
    print("Gmail: drafts only; no send scope. Calendar: follow-up events only.")


if __name__ == "__main__":
    main()
