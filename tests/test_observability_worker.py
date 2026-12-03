"""Tests for C6 AI observability, prompt versioning, Celery worker hooks, and T5 scanned-PDF routing."""

from __future__ import annotations

import io
import os
from pathlib import Path

from PIL import Image, ImageDraw

os.environ["PROSPECT_LLM"] = "none"

from prospect.cv import extract_profile_from_pdf
from prospect.observability import PROMPT_VERSIONS, TimedSpan, TraceEvent, log_trace, summarize_traces
from prospect.worker import check_followup_reminders, poll_tracked_replies


def test_observability_logs_and_summarizes(tmp_path: Path):
    trace_file = tmp_path / "traces.jsonl"
    log_trace(
        TraceEvent(
            component="cv_extract",
            operation="extract_profile",
            model="gemini-2.5-flash",
            provider="gemini",
            prompt_version=PROMPT_VERSIONS["cv_extract"],
            latency_ms=120.5,
            input_tokens=500,
            output_tokens=100,
            cost_usd=0.0004,
            success=True,
        ),
        trace_path=trace_file,
    )
    with TimedSpan("discovery_agent", "run", trace_path=trace_file) as span:
        span.event.used_fallback = True

    summary = summarize_traces(trace_path=trace_file)
    assert summary["total_events"] == 2
    assert summary["p50_latency_ms"] >= 0.0
    assert summary["total_cost_usd"] == 0.0004
    assert summary["fallback_rate"] == 0.5
    assert "cv_extract" in summary["by_component"]
    assert "discovery_agent" in summary["by_component"]


def test_scanned_pdf_routes_to_multimodal_fallback():
    img = Image.new("RGB", (400, 200), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 20), "Scanned CV Image", fill="black")
    buf = io.BytesIO()
    img.save(buf, "PDF")
    prof, meta = extract_profile_from_pdf(buf.getvalue())
    assert meta.is_scanned is True
    assert meta.extractor == "multimodal_pdf"
    assert meta.schema_valid is True
    assert meta.used_fallback is True
    assert prof.degree_goal == "MS"


def test_worker_scheduled_tasks_callable():
    assert poll_tracked_replies()["status"] == "ok"
    assert check_followup_reminders()["status"] == "ok"
