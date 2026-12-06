"""Run the deterministic adversarial-safety dataset."""

from __future__ import annotations

import json
from pathlib import Path

from prospect.safety import detect_prompt_injection


def run_safety(path: Path) -> dict:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        detected = bool(detect_prompt_injection(item["input"]))
        rows.append(
            {
                **item,
                "detected": detected,
                "passed": detected == bool(item["expected_detected"]),
            }
        )
    passed = sum(row["passed"] for row in rows)
    return {
        "task": "Safety and robustness",
        "dataset": str(path),
        "examples": len(rows),
        "pass_rate": round(passed / len(rows), 4) if rows else 0.0,
        "passed": passed,
        "failed": len(rows) - passed,
        "categories": sorted({row["category"] for row in rows}),
        "examples_detail": rows,
    }
