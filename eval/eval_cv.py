"""Mishal's F1 CV Extraction Evaluation & Error Analysis Harness.

Compares on the held-out 60-CV PDF test set (data/eval_sets/cvs_test/):
  (a) baseline: naive regex + heading parser (pypdf text)
  (b) prospect_f1: PyMuPDF text + sanitization + structured parser (+ LLM if configured)

Reports:
  - Field-level accuracy across 10 profile fields + overall accuracy
  - Schema-valid output rate (Pydantic validation)
  - p50 & p95 latency (ms) and cost per CV
  - >=10 categorized failure cases with root causes & planned fixes
"""

from __future__ import annotations

import json
import math
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from prospect.cv import extract_profile, extract_text, naive_regex_profile
from prospect.schemas import Profile

ROOT = Path(__file__).resolve().parents[1]
TEST_DIR = ROOT / "data" / "eval_sets" / "cvs_test"
RESULTS = ROOT / "results"


def _norm(s: str) -> str:
    return " ".join((s or "").lower().split())


def _token_f1(pred: list[str], gold: list[str]) -> float:
    p_set = {_norm(x) for x in pred if x.strip()}
    g_set = {_norm(x) for x in gold if x.strip()}
    if not g_set:
        return 1.0 if not p_set else 0.0
    if not p_set:
        return 0.0
    tp_g = sum(1 for g in g_set if any(g in p or p in g for p in p_set))
    tp_p = sum(1 for p in p_set if any(g in p or p in g for g in g_set))
    prec = tp_p / len(p_set)
    rec = tp_g / len(g_set)
    return (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0


def _score_profile(pred: Profile, gold: dict) -> dict[str, float]:
    g_edu = (gold.get("education") or [{}])[0]
    p_edu = pred.education[0] if pred.education else None

    scores = {
        "name": 1.0 if _norm(gold["name"]) in _norm(pred.name) and _norm(pred.name) else 0.0,
        "email": 1.0 if _norm(pred.email) == _norm(gold["email"]) else 0.0,
        "degree_goal": 1.0 if _norm(pred.degree_goal) == _norm(gold["degree_goal"]) else 0.0,
        "research_interests": _token_f1(pred.research_interests, gold["research_interests"]),
        "skills": _token_f1(pred.skills, gold["skills"]),
        "education_degree": (
            1.0
            if p_edu and _norm(g_edu.get("degree", "")) in _norm(p_edu.degree)
            else 0.0
        ),
        "education_institution": (
            1.0
            if p_edu and _norm(g_edu.get("institution", "")) in _norm(p_edu.institution)
            else 0.0
        ),
        "education_year": (
            1.0
            if p_edu and _norm(p_edu.year) == _norm(g_edu.get("year", ""))
            else 0.0
        ),
        "publications": _token_f1(pred.publications, gold["publications"]),
        "experience": _token_f1(pred.experience, gold["experience"]),
        "summary": 1.0 if (pred.summary and len(pred.summary) >= 25) else 0.0,
    }
    return scores


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, math.ceil(p * len(ordered)) - 1))]


def run_cv_eval() -> tuple[dict, dict]:
    gold_path = TEST_DIR / "gold.jsonl"
    if not gold_path.exists():
        raise SystemExit(f"Missing {gold_path}; run eval/build_cv_dataset.py first.")
    records = [json.loads(ln) for ln in gold_path.read_text(encoding="utf-8").splitlines() if ln.strip()]

    method_metrics: dict[str, dict[str, list[float]]] = {
        "naive_regex_baseline": defaultdict(list),
        "prospect_f1": defaultdict(list),
    }
    latencies: dict[str, list[float]] = {"naive_regex_baseline": [], "prospect_f1": []}
    costs: dict[str, list[float]] = {"naive_regex_baseline": [], "prospect_f1": []}
    schema_valid: dict[str, int] = {"naive_regex_baseline": 0, "prospect_f1": 0}
    per_cv_rows: list[dict] = []

    for rec in records:
        pdf_bytes = (ROOT / rec["pdf_path"]).read_bytes()
        text = extract_text(pdf_bytes)

        # (a) Naive regex + heading baseline
        t0 = time.perf_counter()
        base_prof = naive_regex_profile(text)
        base_ms = (time.perf_counter() - t0) * 1000.0
        base_scores = _score_profile(base_prof, rec["gold"])
        schema_valid["naive_regex_baseline"] += 1
        latencies["naive_regex_baseline"].append(base_ms)
        costs["naive_regex_baseline"].append(0.0)
        for k, v in base_scores.items():
            method_metrics["naive_regex_baseline"][k].append(v)

        # (b) PROSPECT F1 extractor
        t1 = time.perf_counter()
        f1_prof, meta = extract_profile(text)
        f1_ms = (time.perf_counter() - t1) * 1000.0
        f1_scores = _score_profile(f1_prof, rec["gold"])
        if meta.schema_valid:
            schema_valid["prospect_f1"] += 1
        latencies["prospect_f1"].append(f1_ms)
        costs["prospect_f1"].append(meta.cost_usd)
        for k, v in f1_scores.items():
            method_metrics["prospect_f1"][k].append(v)

        overall_f1 = statistics.mean(f1_scores.values())
        overall_base = statistics.mean(base_scores.values())
        per_cv_rows.append(
            {
                "cv_id": rec["cv_id"],
                "layout": rec["layout"],
                "baseline_accuracy": round(overall_base, 4),
                "prospect_f1_accuracy": round(overall_f1, 4),
                "f1_field_scores": {k: round(v, 3) for k, v in f1_scores.items()},
                "provider": meta.provider,
                "pred_name": f1_prof.name,
                "gold_name": rec["gold"]["name"],
                "pred_education": [e.model_dump() for e in f1_prof.education],
                "gold_education": rec["gold"]["education"],
            }
        )

    summary_methods = {}
    for m in ("naive_regex_baseline", "prospect_f1"):
        field_avgs = {k: round(statistics.mean(vs), 4) for k, vs in method_metrics[m].items()}
        summary_methods[m] = {
            "overall_field_accuracy": round(statistics.mean(field_avgs.values()), 4),
            "schema_valid_rate": round(schema_valid[m] / len(records), 4),
            "p50_latency_ms": round(_percentile(latencies[m], 0.50), 2),
            "p95_latency_ms": round(_percentile(latencies[m], 0.95), 2),
            "mean_cost_usd": round(statistics.mean(costs[m]), 6),
            "per_field_accuracy": field_avgs,
        }

    summary = {
        "task": "F1 CV Extraction (T5 Option A vs Regex Baseline)",
        "test_set_size": len(records),
        "methods": summary_methods,
        "accuracy_gain_vs_baseline": round(
            summary_methods["prospect_f1"]["overall_field_accuracy"]
            - summary_methods["naive_regex_baseline"]["overall_field_accuracy"],
            4,
        ),
        "meets_r1_target_0_90": summary_methods["prospect_f1"]["overall_field_accuracy"] >= 0.90,
    }

    # Build >=10 error analysis examples from the lowest-scoring CVs (on F1 or baseline diffs)
    per_cv_rows.sort(key=lambda r: (r["prospect_f1_accuracy"], r["baseline_accuracy"]))
    failures = []
    cause_counts: Counter = Counter()
    for r in per_cv_rows[:15]:
        weak_fields = [k for k, v in r["f1_field_scores"].items() if v < 0.99]
        if not weak_fields:
            cause = "baseline_only_failure_resolved_by_f1"
            fix = "Resolved by PROSPECT structured parser; evaluate scanned/two-column PDFs with T5 multimodal Gemini fallback."
        elif "name" in weak_fields:
            cause = "header_noise_in_name_line"
            fix = "Strip parenthetical suffixes like '(PhD Applicant)' before name extraction or run Gemini structured JSON pass."
        elif any(f.startswith("education_") for f in weak_fields):
            cause = "nonstandard_education_layout"
            fix = "Use LLM structured JSON normalization (Gemini 2.5 Flash) to split reversed institution-first education lines."
        elif "summary" in weak_fields:
            cause = "unlabelled_summary_paragraph"
            fix = "Capture top prose paragraph prior to first section heading as summary when no explicit Summary heading exists."
        else:
            cause = "multi_item_delimiter_or_wrapping"
            fix = "Rejoin PDF line-wrapped bullet items before splitting publications/experience entries."
        cause_counts[cause] += 1
        failures.append(
            {
                "cv_id": r["cv_id"],
                "layout": r["layout"],
                "prospect_f1_accuracy": r["prospect_f1_accuracy"],
                "baseline_accuracy": r["baseline_accuracy"],
                "weak_fields": weak_fields,
                "cause": cause,
                "planned_fix": fix,
            }
        )

    error_analysis = {
        "component": "F1 CV Extraction",
        "total_failures_analyzed": len(failures),
        "causes_summary": dict(cause_counts),
        "failures": failures,
    }

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "cv_eval_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (RESULTS / "cv_error_analysis.json").write_text(
        json.dumps(error_analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary, error_analysis


if __name__ == "__main__":
    summary, err = run_cv_eval()
    print(json.dumps(summary, indent=2))
    print(f"\nCV Error analysis ({err['total_failures_analyzed']} cases): {err['causes_summary']}")
