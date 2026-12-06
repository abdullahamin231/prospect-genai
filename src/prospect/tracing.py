"""Uniform observability for every model and tool call.

Langfuse is used when ``LANGFUSE_PUBLIC_KEY`` is configured. In every other
environment the same event is appended to ``results/traces.jsonl``, so the
latency/cost dashboard works offline and the evaluation harness has a stable
record format. No prompt or completion is written to the trace unless
``PROSPECT_TRACE_PROMPTS=1``; student data stays out of logs by default.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from . import config

_LOCK = threading.Lock()
_LANGFUSE = None
_LANGFUSE_TRIED = False
_CAPTURE_PROMPTS = os.getenv("PROSPECT_TRACE_PROMPTS", "0") == "1"


def _langfuse():
    global _LANGFUSE, _LANGFUSE_TRIED
    if _LANGFUSE_TRIED:
        return _LANGFUSE
    _LANGFUSE_TRIED = True
    if not (config.LANGFUSE_PUBLIC_KEY and config.LANGFUSE_SECRET_KEY):
        return None
    try:  # optional dependency
        from langfuse import Langfuse

        _LANGFUSE = Langfuse(
            public_key=config.LANGFUSE_PUBLIC_KEY,
            secret_key=config.LANGFUSE_SECRET_KEY,
            host=config.LANGFUSE_HOST,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[tracing] Langfuse unavailable: {exc}")
        _LANGFUSE = None
    return _LANGFUSE


def record(
    *,
    kind: str,
    name: str,
    provider: str = "",
    model: str = "",
    latency_ms: float = 0.0,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: float = 0.0,
    ok: bool = True,
    error: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict:
    """Record one trace event and return the stored row."""
    event = {
        "ts": time.time(),
        "kind": kind,
        "name": name,
        "provider": provider,
        "model": model,
        "latency_ms": round(float(latency_ms), 1),
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "cost_usd": round(float(cost_usd), 6),
        "ok": bool(ok),
        "error": error[:400],
        "metadata": metadata or {},
    }
    path = Path(config.TRACE_PATH)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        pass

    client = _langfuse()
    if client is not None:
        try:
            client.create_event(
                name=name,
                input=metadata.get("prompt") if _CAPTURE_PROMPTS and metadata else None,
                output=metadata.get("output") if _CAPTURE_PROMPTS and metadata else None,
                metadata={**event, "prompt_version": config.PROMPT_VERSION},
            )
        except Exception:  # noqa: BLE001
            pass
    return event


def summary(path: Path | None = None) -> dict:
    """Aggregate a trace file into p50/p95 latency, cost and failure rate."""
    import statistics

    path = Path(path or config.TRACE_PATH)
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    if not rows:
        return {"events": 0, "by_kind": {}, "by_model": {}}

    def block(items: list[dict]) -> dict:
        latencies = sorted(float(r.get("latency_ms", 0)) for r in items)
        successful = [r for r in items if r.get("ok", True)]
        success_latencies = sorted(float(r.get("latency_ms", 0)) for r in successful)

        def pct(values: list[float], q: float) -> float:
            if not values:
                return 0.0
            return values[min(len(values) - 1, int(q * len(values)))]

        return {
            "events": len(items),
            "successful_events": len(successful),
            "p50_latency_ms": round(statistics.median(latencies), 1) if latencies else 0.0,
            "p95_latency_ms": round(pct(latencies, 0.95), 1),
            "mean_latency_ms": round(statistics.mean(latencies), 1) if latencies else 0.0,
            # Failed calls include retries and timeouts; successful-call latency is
            # the number that describes model speed.
            "p50_latency_ms_success": round(statistics.median(success_latencies), 1)
            if success_latencies
            else 0.0,
            "p95_latency_ms_success": round(pct(success_latencies, 0.95), 1),
            "cost_usd": round(sum(float(r.get("cost_usd", 0)) for r in items), 6),
            "input_tokens": sum(int(r.get("input_tokens", 0)) for r in items),
            "output_tokens": sum(int(r.get("output_tokens", 0)) for r in items),
            "failure_rate": round((len(items) - len(successful)) / max(1, len(items)), 4),
        }

    by_kind: dict[str, list[dict]] = {}
    by_model: dict[str, list[dict]] = {}
    for row in rows:
        by_kind.setdefault(row.get("kind", "unknown"), []).append(row)
        by_model.setdefault(row.get("model") or "deterministic", []).append(row)
    return {
        "events": len(rows),
        "by_kind": {k: block(v) for k, v in by_kind.items()},
        "by_model": {k: block(v) for k, v in by_model.items()},
    }
