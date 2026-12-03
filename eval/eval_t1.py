"""Mishal's T1 Retrieval Evaluation & Error Analysis Harness.

Compares all four T1 retrieval methods on the held-out OpenAlex seed set:
  (a) bm25
  (b) dense (BAAI/bge-small-en-v1.5)
  (c) hybrid (BM25 + dense with Reciprocal Rank Fusion)
  (d) hybrid_rerank (hybrid + cross-encoder reranker)

Outputs:
  results/t1_summary.json         aggregate metrics + p50/p95 latency + decision rule
  results/t1_examples.jsonl       per-query per-method rankings and metrics
  results/t1_error_analysis.json  >=10 categorized failure examples with causes & fixes
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from prospect.corpus import Corpus
from prospect.retrieval import ProfessorIndex
from prospect.schemas import Profile

METHODS = ("bm25", "dense", "hybrid", "hybrid_rerank")


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _topic_ids(rows: list[dict]) -> set[str]:
    return {str(t.get("id")) for t in rows if t.get("id")}


def _profile(seed: dict) -> Profile:
    topics = [str(t.get("name", "")) for t in seed.get("topics", []) if t.get("name")]
    return Profile(
        name="Held-Out Applicant",
        degree_goal="MS",
        research_interests=topics[:8],
        publications=[seed.get("title", "")],
        summary=(seed.get("abstract") or "")[:1000],
    )


def _relevant(corpus: Corpus, seed: dict) -> list[str]:
    seed_topics = _topic_ids(seed.get("topics", []))
    inst = seed.get("institution_id")
    return sorted(
        p.id
        for p in corpus.professors.values()
        if p.institution_id == inst and seed_topics & _topic_ids(p.topics)
    )


def _dcg(rel: list[int], k: int) -> float:
    return sum(r / math.log2(i + 2) for i, r in enumerate(rel[:k]))


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(p * len(ordered)) - 1))
    return ordered[idx]


def _classify_failure(seed: dict, relevant_ids: list[str], top5_ids: list[str], corpus: Corpus) -> tuple[str, str]:
    abstract = (seed.get("abstract") or "").strip()
    topics = [t.get("name", "") for t in seed.get("topics", [])]
    missed_profs = [corpus.professors[pid] for pid in relevant_ids if pid not in top5_ids]
    top_profs = [corpus.professors[pid] for pid in top5_ids if pid in corpus.professors]

    if len(abstract) < 180:
        return (
            "short_or_sparse_abstract",
            "Expand student query with thesis keywords and extracted CV skills instead of relying solely on short abstracts.",
        )
    if len(relevant_ids) <= 2:
        return (
            "niche_topic_few_faculty",
            "Use query expansion / OpenAlex parent-subfield fallback and broaden candidate pool when <=2 faculty share an exact topic ID.",
        )
    if missed_profs and all(len(corpus.papers_for(p.id)) <= 2 for p in missed_profs):
        return (
            "sparse_professor_document",
            "Backfill up to 8 recent papers via OpenAlex author endpoint when a professor has <=2 papers in the institution snapshot.",
        )
    if top_profs and any(
        any(t.lower() in " ".join(p.topic_names).lower() for t in topics) for p in top_profs
    ):
        return (
            "silver_label_granularity_mismatch",
            "Replace exact OpenAlex topic-ID silver labels with two-annotator human fit grades (0/1/2) on 60 profiles x 30 professors.",
        )
    return (
        "terminology_or_subfield_drift",
        "Weight recent paper titles/topics higher in dense+BM25 fusion and tune RRF k + cross-encoder input truncation (512->1024 tokens).",
    )


def run_t1(corpus: Corpus, seeds: list[dict], limit: int, out_dir: Path) -> tuple[dict, dict]:
    indexes: dict[str, ProfessorIndex] = {}
    rows: list[dict] = []
    agg: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    seed_by_id = {s["id"]: s for s in seeds}
    usable = 0

    for seed in seeds[:limit]:
        relevant = _relevant(corpus, seed)
        if not relevant:
            continue
        inst = seed["institution_id"]
        if inst not in indexes:
            ids = [p.id for p in corpus.professors.values() if p.institution_id == inst]
            indexes[inst] = ProfessorIndex(corpus, ids)
            # Warm up dense embeddings once per institution (offline index build cost, not query latency)
            _ = indexes[inst].embeddings

        profile = _profile(seed)
        query = profile.search_text()
        rel_set = set(relevant)
        usable += 1

        for method in METHODS:
            t0 = time.perf_counter()
            ranked = indexes[inst].rank(query, method=method, k=20)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            ranked_ids = [pid for pid, _ in ranked]
            rel_vec = [int(pid in rel_set) for pid in ranked_ids]

            recall_20 = sum(rel_vec[:20]) / len(rel_set)
            first_hit = next((i + 1 for i, v in enumerate(rel_vec) if v), 0)
            mrr = 1.0 / first_hit if first_hit else 0.0
            ideal_n = min(10, len(rel_set))
            ideal = _dcg([1] * ideal_n, 10)
            ndcg_10 = _dcg(rel_vec, 10) / ideal if ideal else 0.0

            item = {
                "seed_id": seed.get("id"),
                "seed_title": seed.get("title", ""),
                "institution_id": inst,
                "method": method,
                "candidate_pool_size": len(indexes[inst].ids),
                "relevant_count": len(rel_set),
                "recall_at_20": round(recall_20, 4),
                "mrr": round(mrr, 4),
                "ndcg_at_10": round(ndcg_10, 4),
                "latency_ms": round(latency_ms, 2),
                "ranking_top10": ranked_ids[:10],
                "relevant_ids": relevant,
            }
            rows.append(item)
            for m in ("recall_at_20", "mrr", "ndcg_at_10", "latency_ms"):
                agg[method][m].append(item[m])

    methods_summary: dict[str, dict] = {}
    for method in METHODS:
        vals = agg[method]
        if not vals["ndcg_at_10"]:
            continue
        methods_summary[method] = {
            "ndcg_at_10": round(statistics.mean(vals["ndcg_at_10"]), 4),
            "recall_at_20": round(statistics.mean(vals["recall_at_20"]), 4),
            "mrr": round(statistics.mean(vals["mrr"]), 4),
            "p50_latency_ms": round(_percentile(vals["latency_ms"], 0.50), 2),
            "p95_latency_ms": round(_percentile(vals["latency_ms"], 0.95), 2),
            "mean_latency_ms": round(statistics.mean(vals["latency_ms"]), 2),
        }

    # Apply proposal Section 6 T1 decision rule:
    # "Best nDCG@10; drop the reranker if it adds under 2 points (0.02) but over 500 ms"
    best_method = max(methods_summary, key=lambda m: methods_summary[m]["ndcg_at_10"])
    decision_note = f"Best nDCG@10 is {best_method} ({methods_summary[best_method]['ndcg_at_10']})."
    selected_method = best_method
    if "hybrid" in methods_summary and "hybrid_rerank" in methods_summary:
        gain = methods_summary["hybrid_rerank"]["ndcg_at_10"] - methods_summary["hybrid"]["ndcg_at_10"]
        lat_diff = methods_summary["hybrid_rerank"]["p50_latency_ms"] - methods_summary["hybrid"]["p50_latency_ms"]
        if best_method == "hybrid_rerank" and gain < 0.02 and lat_diff > 500.0:
            selected_method = "hybrid"
            decision_note = (
                f"Reranker gained only {gain:+.4f} nDCG@10 (<0.02) while adding {lat_diff:.1f} ms (>500 ms); "
                "dropped per Section 6 decision rule in favor of hybrid."
            )

    bm25_ndcg = methods_summary.get("bm25", {}).get("ndcg_at_10", 0.0)
    best_ndcg = methods_summary.get(selected_method, {}).get("ndcg_at_10", 0.0)

    summary = {
        "task": "T1 Professor Ranking (F3)",
        "label_definition": "same institution and at least one exact OpenAlex topic-ID overlap",
        "label_type": "silver proxy (reproducible OpenAlex benchmark; human 60x30 grades layered separately)",
        "corpus_stats": {
            "universities": len(corpus.institutions),
            "professors": len(corpus.professors),
            "papers": len(corpus.papers),
        },
        "seed_examples_available": min(limit, len(seeds)),
        "usable_examples": usable,
        "methods": methods_summary,
        "selected_method": selected_method,
        "ndcg_delta_vs_bm25": round(best_ndcg - bm25_ndcg, 4),
        "decision_note": decision_note,
    }

    # Build >=10 categorized failure cases from the selected method's worst-performing queries
    selected_rows = [r for r in rows if r["method"] == selected_method]
    selected_rows.sort(key=lambda r: (r["ndcg_at_10"], r["mrr"], r["recall_at_20"]))
    failures = []
    cause_counts: Counter = Counter()
    for r in selected_rows:
        if r["ndcg_at_10"] >= 1.0 and len(failures) >= 12:
            break
        seed = seed_by_id[r["seed_id"]]
        cause, fix = _classify_failure(seed, r["relevant_ids"], r["ranking_top10"][:5], corpus)
        cause_counts[cause] += 1
        top_names = [corpus.professors[pid].name for pid in r["ranking_top10"][:3] if pid in corpus.professors]
        missed = [
            corpus.professors[pid].name
            for pid in r["relevant_ids"]
            if pid not in r["ranking_top10"][:5] and pid in corpus.professors
        ][:3]
        failures.append(
            {
                "seed_id": r["seed_id"],
                "institution_id": r["institution_id"],
                "seed_title": r["seed_title"][:120],
                "method": selected_method,
                "ndcg_at_10": r["ndcg_at_10"],
                "mrr": r["mrr"],
                "recall_at_20": r["recall_at_20"],
                "top3_predicted": top_names,
                "missed_relevant_in_top5": missed,
                "cause": cause,
                "planned_fix": fix,
            }
        )
        if len(failures) >= 15:
            break

    error_analysis = {
        "component": "T1 Professor Ranking (F3)",
        "method_analyzed": selected_method,
        "total_failures_analyzed": len(failures),
        "causes_summary": dict(cause_counts),
        "failures": failures,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "t1_examples.jsonl").open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out_dir / "t1_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "t1_error_analysis.json").write_text(
        json.dumps(error_analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary, error_analysis


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    corpus = Corpus()
    seeds_path = corpus.dir / "seeds.jsonl"
    if not seeds_path.exists():
        raise SystemExit(f"Missing {seeds_path}; run scripts/fetch_openalex.py first.")
    seeds = _jsonl(seeds_path)
    out_dir = args.output or corpus.dir.parent / "results"
    summary, err = run_t1(corpus, seeds, args.limit, out_dir)
    print(json.dumps(summary, indent=2))
    print(f"\nError analysis written ({err['total_failures_analyzed']} cases): {err['causes_summary']}")


if __name__ == "__main__":
    main()
