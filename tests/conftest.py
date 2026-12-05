"""Test fixtures.

The API module constructs its service at import time, so the database path and
provider choice must be set before ``prospect.api`` is imported. Each test
session gets an isolated SQLite file and a local outbox directory.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

ROOT = Path(tempfile.mkdtemp(prefix="prospect-tests-"))
os.environ["PROSPECT_DB"] = str(ROOT / "test.sqlite3")
os.environ["PROSPECT_OUTBOX"] = str(ROOT / "outbox")
os.environ["PROSPECT_UPLOADS"] = str(ROOT / "uploads")
os.environ["PROSPECT_LLM"] = "none"
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("OPENAI_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from prospect.api import app, service  # noqa: E402


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def profile_id() -> str:
    user_id = service.repo.ensure_demo_user()
    return service.repo.create_profile(
        user_id,
        "cv.pdf",
        "Demo Student\nResearch interests: privacy, machine learning\nSkills: Python",
        {
            "name": "Demo Student",
            "email": "demo@example.edu",
            "degree_goal": "MS",
            "research_interests": ["privacy", "machine learning"],
            "skills": ["Python"],
            "education": [],
            "publications": [],
            "experience": [],
            "summary": "A student working on privacy-preserving machine learning.",
        },
        {"provider": "deterministic"},
    )
