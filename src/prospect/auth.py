"""Minimal Google identity support for the API.

The Next.js app owns the interactive OAuth login and forwards the Google ID
token as ``Authorization: Bearer <id_token>``. The API verifies the token with
Google's tokeninfo endpoint when ``GOOGLE_CLIENT_ID`` is configured. In local
demo mode there is no token and the request is treated as the demo student.

This module deliberately does not implement password auth: the product uses
Google OAuth only, with the least-privilege Gmail/Calendar scopes.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

from fastapi import Request

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
DEMO_EMAIL = os.getenv("PROSPECT_DEMO_EMAIL", "demo@prospect.local")


def identity(request: Request) -> dict:
    header = request.headers.get("authorization", "")
    email_header = request.headers.get("x-user-email", "")
    if header.lower().startswith("bearer "):
        token = header.split(" ", 1)[1].strip()
        verified = _verify_google_token(token)
        if verified:
            return verified
        return {"email": DEMO_EMAIL, "name": "Demo Student", "verified": False, "error": "invalid token"}
    if email_header:
        return {"email": email_header, "name": email_header.split("@")[0], "verified": False}
    return {"email": DEMO_EMAIL, "name": "Demo Student", "verified": False}


def _verify_google_token(token: str) -> dict | None:
    if not GOOGLE_CLIENT_ID:
        return None
    url = "https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode({"id_token": token})
    try:
        with urllib.request.urlopen(url, timeout=8) as response:
            data = json.load(response)
    except Exception:  # noqa: BLE001
        return None
    if data.get("aud") != GOOGLE_CLIENT_ID:
        return None
    if data.get("email_verified") not in ("true", True):
        return None
    return {
        "email": data.get("email", DEMO_EMAIL),
        "name": data.get("name", ""),
        "picture": data.get("picture", ""),
        "verified": True,
    }
