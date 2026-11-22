"""Run the initial T1 retrieval and T2 grounded-drafting comparisons.

The OpenAlex topic IDs provide silver labels for this pilot: a seed paper is
relevant to professors in the same institution with an exact topic-ID overlap.
These labels are a reproducible proxy, not human relevance judgments. T2 writes
every generated email to JSONL so the team can add two-rater personalization
scores before presenting results.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from prospect.corpus import Corpus
from prospect.draft import draft_email
from prospect.retrieval import ProfessorIndex
from prospect.schemas import Profile
from prospect.verify import Verifier

METHODS = ("bm25", "dense", "hybrid", "hybrid_rerank")
DRAFT_MODES = ("no_retrieval", "rag", "rag_verified")


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _topic_ids(rows: list[dict]) -> set[str]:
    return {str(topic.get("id")) for topic in rows if topic.get("id")}


def _profile(seed: dict) -> Profile:
    topics = [str(t.get("name", "")) for t in seed.get("topics", []) if t.get("name")]
    return Profile(
        name="Demo Applicant",
        degree_goal="MS",
        research_interests=topics[:8],
        publications=[seed.get("title", "")],
        summary=(seed.get("abstract") or "")[:1000],
    )


def _relevant(corpus: Corpus, seed: dict) -> list[str]:
    seed_topics = _topic_ids(seed.get("topics", []))
    inst = seed.get("institution_id")
    return sorted(
        professor.id
        for professor in corpus.professors.values()
        if professor.institution_id == inst and seed_topics & _topic_ids(professor.topics)
    )


def _dcg(relevance: list[int], k: int) -> float:
    return sum(rel / math.log2(i + 2) for i, rel in enumerate(relevance[:k]))


def run_t1(corpus: Corpus, seeds: list[dict], limit: int, out_dir: Path) -> dict:
    indexes: dict[str, ProfessorIndex] = {}
    rows: list[dict] = []
    aggregates: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )
    usable = 0
    for seed in seeds[:limit]:
        relevant = _relevant(corpus, seed)
        if not relevant:
            continue
        inst = seed["institution_id"]
        if inst not in indexes:
            ids = [p.id for p in corpus.professors.values() if p.institution_id == inst]
            indexes[inst] = ProfessorIndex(corpus, ids)
        profile = _profile(seed)
        query = profile.search_text()
        relevant_set = set(relevant)
        usable += 1
        for method in METHODS:
            started = time.perf_counter()
            ranked = indexes[inst].rank(query, method=method, k=20)
            latency = (time.perf_counter() - started) * 1000
            ids = [pid for pid, _score in ranked]
            rel = [int(pid in relevant_set) for pid in ids]
            recall = sum(rel[:20]) / len(relevant_set)
            first = next((i + 1 for i, value in enumerate(rel) if value), 0)
            mrr = 1.0 / first if first else 0.0
            ideal_n = min(10, len(relevant_set))
            ideal = _dcg([1] * ideal_n, 10)
            ndcg = _dcg(rel, 10) / ideal if ideal else 0.0
            item = {
                "seed_id": seed.get("id"),
                "institution_id": inst,
                "method": method,
                "relevant_count": len(relevant_set),
                "recall_at_20": recall,
                "mrr": mrr,
                "ndcg_at_10": ndcg,
                "latency_ms": latency,
                "ranking": ids,
            }
            rows.append(item)
            for metric in ("recall_at_20", "mrr", "ndcg_at_10", "latency_ms"):
                aggregates[method][metric].append(item[metric])

    summary = {
        "task": "T1 retrieval",
        "label_definition": "same institution and at least one exact OpenAlex topic-ID overlap",
        "label_type": "silver proxy; not human judgments",
        "seed_examples_available": min(limit, len(seeds)),
        "usable_examples": usable,
        "methods": {
            method: {
                metric: round(statistics.mean(values), 4) if values else None
                for metric, values in metrics.items()
            }
            for method, metrics in aggregates.items()
        },
    }
    _write_results(out_dir, "t1", rows, summary)
    return summary


def run_t2(corpus: Corpus, seeds: list[dict], limit: int, out_dir: Path) -> dict:
    rng = random.Random(4009)
    selected = []
    for seed in seeds:
        relevant = _relevant(corpus, seed)
        if relevant:
            selected.append((seed, rng.choice(relevant)))
        if len(selected) >= limit:
            break

    verifier = Verifier()
    rows: list[dict] = []
    grouped: dict[str, list[dict]] = defaultdict(list)
    for index, (seed, professor_id) in enumerate(selected, start=1):
        profile = _profile(seed)
        professor = corpus.professors[professor_id]
        papers = corpus.papers_for(professor_id, 8)
        for mode in DRAFT_MODES:
            started = time.perf_counter()
            result = draft_email(
                profile,
                professor,
                papers,
                mode=mode,
                degree="MS",
                intake="Fall 2027",
                verifier=verifier,
            )
            latency_ms = (time.perf_counter() - started) * 1000
            claims = [claim.model_dump() for claim in result.claims]
            claim_count = len(claims)
            unsupported = sum(not bool(claim.get("supported")) for claim in claims)
            row = {
                "example": index,
                "seed_id": seed.get("id"),
                "professor_id": professor_id,
                "mode": mode,
                "claim_count": claim_count,
                "unsupported_claims": unsupported,
                "unsupported_claim_rate": unsupported / claim_count if claim_count else None,
                "verified": result.verified,
                "word_count": result.word_count,
                "latency_ms": latency_ms,
                "cost_usd": result.cost_usd,
                "subject": result.subject,
                "body": result.body,
                "claims": claims,
                "personalization_rater_1": None,
                "personalization_rater_2": None,
            }
            rows.append(row)
            grouped[mode].append(row)

    summary = {
        "task": "T2 grounded drafting",
        "examples": len(selected),
        "modes": {},
        "note": "Personalization ratings are left blank for two human raters.",
    }
    for mode, items in grouped.items():
        rates = [r["unsupported_claim_rate"] for r in items if r["unsupported_claim_rate"] is not None]
        summary["modes"][mode] = {
            "unsupported_claim_rate": round(statistics.mean(rates), 4) if rates else None,
            "examples_with_unsupported_claims": sum(r["unsupported_claims"] > 0 for r in items),
            "mean_latency_ms": round(statistics.mean(r["latency_ms"] for r in items), 1) if items else None,
            "p95_latency_ms": round(_percentile([r["latency_ms"] for r in items], 0.95), 1) if items else None,
            "mean_cost_usd": round(statistics.mean(r["cost_usd"] for r in items), 6) if items else None,
            "mean_words": round(statistics.mean(r["word_count"] for r in items), 1) if items else None,
        }
    _write_results(out_dir, "t2", rows, summary)
    return summary


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(p * len(ordered)) - 1)]


def _write_results(out_dir: Path, prefix: str, rows: list[dict], summary: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / f"{prefix}_examples.jsonl").open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out_dir / f"{prefix}_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=("t1", "t2", "all"), default="all")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    corpus = Corpus()
    seeds_path = corpus.dir / "seeds.jsonl"
    if not seeds_path.exists():
        parser.error(f"Missing {seeds_path}; run scripts/fetch_openalex.py first")
    seeds = _jsonl(seeds_path)
    out_dir = args.output or corpus.dir.parent / "results"
    if args.task in ("t1", "all"):
        print(json.dumps(run_t1(corpus, seeds, args.limit, out_dir), indent=2))
    if args.task in ("t2", "all"):
        print(json.dumps(run_t2(corpus, seeds, args.limit, out_dir), indent=2))


if __name__ == "__main__":
    main()
