#!/usr/bin/env python3
"""CI guard: PROSPECT may create Gmail drafts, but it must never send mail.

The check fails on the Gmail send endpoint, a send scope, or a send helper in
the product code. Tests and documentation are allowed to mention the endpoint
in order to assert its absence.

Usage: python scripts/check_no_send.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN = [
    ROOT / "src",
    ROOT / "scripts",
    ROOT / "web" / "app",
    ROOT / "web" / "auth.ts",
]

# Patterns that would indicate an actual send capability.
FORBIDDEN = [
    (re.compile(r"messages\(\)\s*\.\s*send\b"), "Gmail messages().send call"),
    (re.compile(r"drafts\(\)\s*\.\s*send\b"), "Gmail drafts().send call"),
    (re.compile(r"gmail\.send\b"), "gmail.send scope"),
    (re.compile(r"users\(\)\s*\.\s*messages\(\)\s*\.\s*send\b"), "Gmail users.messages.send"),
    (re.compile(r"\.send_message\("), "send_message helper"),
]

ALLOW = {
    # This file lists the patterns it forbids.
    "check_no_send.py",
    # OAuth documentation explicitly says which scope is *not* requested.
    "gmail_oauth.py",
}


def main() -> int:
    problems: list[str] = []
    for base in SCAN:
        if not base.exists():
            continue
        paths = [base] if base.is_file() else list(base.rglob("*"))
        for path in paths:
            if not path.is_file() or path.name in ALLOW:
                continue
            if path.suffix not in {".py", ".ts", ".tsx", ".js", ".jsx", ".md", ".json", ".yml", ".yaml"}:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for pattern, label in FORBIDDEN:
                if pattern.search(text):
                    problems.append(f"{path.relative_to(ROOT)}: {label}")
    if problems:
        print("Zero-send check FAILED:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print("Zero-send check passed: no Gmail send endpoint or send scope in product code.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
