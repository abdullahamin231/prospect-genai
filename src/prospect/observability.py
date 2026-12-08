"""C6 & D7: AI observability, prompt versioning, latency, cost, and error logging.

Records every LLM and tool call to ``data/traces.jsonl`` (and optionally
forwards traces to Langfuse when ``LANGFUSE_PUBLIC_KEY`` and
``LANGFUSE_SECRET_KEY`` are configured). Exposes p50/p95 latency, cost per
request, and failure/fallback rates for the evaluation report and API.
"""

from __future__ import annotations

import json
import math
import os
import statistics
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config

PROMPT_VERSIONS = {
    "cv_extract": "v1.2.0",
    "discovery_agent": "v1.1.0",
    "fit_explanation": "v1.0.0",
    "email_draft": "v1.0.0",
    "claim_verifier": "v1.0.0",
    "reply_classifier": "v1.0.0",
}

TRACE_FILE = config.DATA / "traces.jsonl"
_LOCK = threading.Lock()


@dataclass
class TraceEvent:
    component: str
    operation: str
    model: str = "deterministic"
    provider: str = "deterministic"
    prompt_version: str = "v1.0.0"
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    success: bool = True
    used_fallback: bool = False
    error: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )


def log_trace(event: TraceEvent, trace_path: Path | None = None) -> None:
    """Append a structured trace event to JSONL and optionally Langfuse."""
    path = Path(trace_path or TRACE_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(event), ensure_ascii=False)
    with _LOCK:
        with path.open("a", encoding="utf-8") as f:
            f.write(payload + "\n")

    if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
        _try_langfuse(event)


def _try_langfuse(event: TraceEvent) -> None:
    try:
        from langfuse import Langfuse  # type: ignore[import-not-found]

        lf = Langfuse()
        lf.trace(
            name=f"{event.component}.{event.operation}",
            metadata={
                "model": event.model,
                "provider": event.provider,
                "prompt_version": event.prompt_version,
                "latency_ms": event.latency_ms,
                "cost_usd": event.cost_usd,
                "success": event.success,
                "used_fallback": event.used_fallback,
                "error": event.error,
                **event.metadata,
            },
        )
    except Exception:  # noqa: BLE001
        pass


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, math.ceil(p * len(ordered)) - 1))]


def summarize_traces(trace_path: Path | None = None, limit: int = 500) -> dict[str, Any]:
    """Compute p50/p95 latency, cost, and failure/fallback rates from logged traces."""
    path = Path(trace_path or TRACE_FILE)
    if not path.exists():
        return {
            "total_events": 0,
            "p50_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "total_cost_usd": 0.0,
            "mean_cost_usd": 0.0,
            "failure_rate": 0.0,
            "fallback_rate": 0.0,
            "by_component": {},
        }
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    events = [json.loads(ln) for ln in lines[-limit:]]
    if not events:
        return {
            "total_events": 0,
            "p50_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "total_cost_usd": 0.0,
            "mean_cost_usd": 0.0,
            "failure_rate": 0.0,
            "fallback_rate": 0.0,
            "by_component": {},
        }

    latencies = [float(e.get("latency_ms", 0.0)) for e in events]
    costs = [float(e.get("cost_usd", 0.0)) for e in events]
    failures = sum(1 for e in events if not e.get("success", True))
    fallbacks = sum(1 for e in events if e.get("used_fallback", False))

    by_comp: dict[str, list[dict]] = {}
    for e in events:
        by_comp.setdefault(e.get("component", "unknown"), []).append(e)

    comp_summary = {}
    for comp, items in by_comp.items():
        c_lat = [float(i.get("latency_ms", 0.0)) for i in items]
        c_cost = [float(i.get("cost_usd", 0.0)) for i in items]
        comp_summary[comp] = {
            "count": len(items),
            "p50_latency_ms": round(_percentile(c_lat, 0.50), 2),
            "p95_latency_ms": round(_percentile(c_lat, 0.95), 2),
            "mean_cost_usd": round(statistics.mean(c_cost), 6),
            "failure_rate": round(sum(1 for i in items if not i.get("success", True)) / len(items), 4),
            "fallback_rate": round(sum(1 for i in items if i.get("used_fallback", False)) / len(items), 4),
        }

    return {
        "total_events": len(events),
        "prompt_versions": PROMPT_VERSIONS,
        "p50_latency_ms": round(_percentile(latencies, 0.50), 2),
        "p95_latency_ms": round(_percentile(latencies, 0.95), 2),
        "total_cost_usd": round(sum(costs), 6),
        "mean_cost_usd": round(statistics.mean(costs), 6),
        "failure_rate": round(failures / len(events), 4),
        "fallback_rate": round(fallbacks / len(events), 4),
        "by_component": comp_summary,
    }


class TimedSpan:
    """Context manager to time and record a component/tool call."""

    def __init__(
        self,
        component: str,
        operation: str,
        model: str = "deterministic",
        provider: str = "deterministic",
        prompt_version: str | None = None,
        trace_path: Path | None = None,
    ):
        self.event = TraceEvent(
            component=component,
            operation=operation,
            model=model,
            provider=provider,
            prompt_version=prompt_version or PROMPT_VERSIONS.get(component, "v1.0.0"),
        )
        self.trace_path = trace_path
        self._t0 = 0.0

    def __enter__(self) -> "TimedSpan":
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, _tb) -> None:
        self.event.latency_ms = round((time.perf_counter() - self._t0) * 1000.0, 2)
        if exc is not None:
            self.event.success = False
            self.event.error = f"{exc_type.__name__}: {exc}"
        log_trace(self.event, self.trace_path)
