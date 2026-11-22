"""Create the local OAuth token used to save approved PROSPECT Gmail drafts."""

from __future__ import annotations

import argparse
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--client-secrets",
        type=Path,
        help="Google OAuth desktop-client JSON. Defaults to PROSPECT_GMAIL_CREDENTIALS.",
    )
    args = parser.parse_args()
    import os

    secret_path = args.client_secrets or Path(os.getenv("PROSPECT_GMAIL_CREDENTIALS", ""))
    if not str(secret_path) or not secret_path.is_file():
        parser.error("provide an existing client-secrets JSON path or set PROSPECT_GMAIL_CREDENTIALS")

    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), SCOPES)
    credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    token_path = secret_path.with_suffix(".token.json")
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    print(f"Gmail compose authorization saved to {token_path}")
    print("The app can now create approved Gmail drafts. It has no send operation.")


if __name__ == "__main__":
    main()
