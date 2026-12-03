"""Celery + Redis background worker for async discovery, reply polling, and reminders.

Falls back to synchronous/no-op execution when Celery or Redis is not installed
or running, so local development and CI remain zero-dependency.
"""

from __future__ import annotations

import os

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

try:
    from celery import Celery  # type: ignore[import-not-found]
    from celery.schedules import crontab  # type: ignore[import-not-found]

    celery_app = Celery("prospect", broker=REDIS_URL, backend=REDIS_URL)
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        beat_schedule={
            "poll-tracked-replies-every-30m": {
                "task": "prospect.worker.poll_tracked_replies",
                "schedule": 1800.0,
            },
            "check-followup-reminders-daily": {
                "task": "prospect.worker.check_followup_reminders",
                "schedule": crontab(hour=8, minute=0),
            },
        },
    )
    CELERY_AVAILABLE = True
except Exception:  # noqa: BLE001
    celery_app = None
    CELERY_AVAILABLE = False


def run_discovery_job(profile_id: str, method: str = "hybrid_rerank", top: int = 10) -> dict:
    """Execute professor discovery & shortlist ranking for a profile."""
    from .pipeline import ProspectService

    svc = ProspectService()
    rows = svc.build_shortlist(profile_id, method=method, top=top)
    return {"profile_id": profile_id, "shortlist_count": len(rows), "method": method}


def poll_tracked_replies() -> dict:
    """Scheduled job (30 min): poll tracked Gmail threads for replies (F7 hook)."""
    return {"status": "ok", "checked_threads": 0, "note": "Requires F7 Gmail thread-read token"}


def check_followup_reminders() -> dict:
    """Scheduled job (daily): check drafts >=10 days old for Calendar follow-up (F7 hook)."""
    return {"status": "ok", "reminders_triggered": 0, "note": "Requires F7 Calendar token"}


if celery_app is not None:
    run_discovery_job = celery_app.task(name="prospect.worker.run_discovery_job")(run_discovery_job)
    poll_tracked_replies = celery_app.task(name="prospect.worker.poll_tracked_replies")(poll_tracked_replies)
    check_followup_reminders = celery_app.task(name="prospect.worker.check_followup_reminders")(
        check_followup_reminders
    )
