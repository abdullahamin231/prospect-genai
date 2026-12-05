"""Shared evaluation utilities: metrics, percentiles, IO and dashboards."""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable


def jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, math.ceil(p * len(ordered)) - 1))]


def latency_block(values: list[float]) -> dict:
    values = [float(v) for v in values if v is not None]
    if not values:
        return {"mean_ms": None, "p50_ms": None, "p95_ms": None, "n": 0}
    return {
        "mean_ms": round(statistics.mean(values), 1),
        "p50_ms": round(percentile(values, 0.50), 1),
        "p95_ms": round(percentile(values, 0.95), 1),
        "n": len(values),
    }


def classification_metrics(gold: list[str], pred: list[str], labels: list[str]) -> dict:
    confusion = {a: {b: 0 for b in labels} for a in labels}
    for g, p in zip(gold, pred):
        if g in confusion and p in confusion[g]:
            confusion[g][p] += 1
    per_class = {}
    f1s = []
    for label in labels:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in labels if other != label)
        fn = sum(confusion[label][other] for other in labels if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        f1s.append(f1)
        per_class[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": tp + fn,
        }
    total = len(gold)
    accuracy = sum(confusion[a][a] for a in labels) / total if total else 0.0
    return {
        "accuracy": round(accuracy, 4),
        "macro_f1": round(sum(f1s) / len(labels), 4) if labels else 0.0,
        "per_class": per_class,
        "confusion_matrix": confusion,
        "n": total,
    }


def group_mean(rows: list[dict], key: str) -> float | None:
    values = [r[key] for r in rows if r.get(key) is not None]
    return round(statistics.mean(values), 4) if values else None


def aggregate_modes(rows: list[dict], modes: list[str]) -> dict:
    out = {}
    for mode in modes:
        items = [r for r in rows if r.get("mode") == mode]
        if not items:
            continue
        rates = [r["unsupported_claim_rate"] for r in items if r.get("unsupported_claim_rate") is not None]
        out[mode] = {
            "examples": len(items),
            "examples_with_claims": sum(1 for r in items if (r.get("claim_count") or 0) > 0),
            "examples_with_unsupported_claims": sum(1 for r in items if (r.get("unsupported_claims") or 0) > 0),
            "unsupported_claim_rate": round(statistics.mean(rates), 4) if rates else None,
            "mean_claims": round(statistics.mean([r.get("claim_count", 0) for r in items]), 2),
            "mean_words": round(statistics.mean([r.get("word_count", 0) for r in items]), 1),
            "banned_phrase_rate": round(
                sum(1 for r in items if r.get("banned_phrases")) / len(items), 4
            ),
            "over_length_rate": round(
                sum(1 for r in items if (r.get("word_count") or 0) > 180) / len(items), 4
            ),
            "latency": latency_block([r.get("latency_ms", 0) for r in items]),
            "cost": {
                "mean_usd": round(statistics.mean([r.get("cost_usd", 0) for r in items]), 6),
                "total_usd": round(sum(r.get("cost_usd", 0) for r in items), 6),
            },
            "model": items[0].get("model", "unknown"),
        }
    return out


def error_groups(rows: list[dict]) -> dict:
    """Count failures by a stable cause taxonomy used in the report."""
    causes = Counter()
    for row in rows:
        for cause in row.get("failure_causes", []) or []:
            causes[cause] += 1
    return dict(causes.most_common())


def latest_dashboard(results_dir: Path) -> dict:
    def load(name: str) -> dict:
        path = results_dir / name
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            return {}

    return {
        "t1": load("t1_summary.json"),
        "t2": load("t2_summary.json"),
        "f4": load("f4_summary.json"),
        "t3": load("t3_summary.json"),
        "t4": load("t4_summary.json"),
        "traces": load("trace_summary.json"),
        "error_analysis": load("error_analysis_summary.json"),
        "provider": load("provider_status.json"),
    }
