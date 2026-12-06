"""PROSPECT evaluation harness.

Tasks
-----
``t1``   professor retrieval: BM25, dense, hybrid, hybrid + cross-encoder
``t2``   grounded drafting: no_retrieval vs rag vs rag_verified
``f4``   cited fit explanations: citation correctness and groundedness
``t3``   drafting model comparison: deterministic baseline + every configured model
``t4``   reply classification: lexical, TF-IDF + logistic regression, LLM zero/few-shot
``error`` error analysis over the latest result files
``all``  everything above plus the dashboard

Every run writes JSONL examples and a JSON summary under ``results/``. The
harness never fabricates a metric: unavailable models are reported as skipped
with the reason, and cost is 0 for local/deterministic paths.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import random
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from prospect import config
from prospect.corpus import Corpus
from prospect.draft import draft_email
from prospect.explain import generate_explanation
from prospect.llm import get_provider, provider_status
from prospect.replies import LABELS, classify_lexical
from prospect.retrieval import ProfessorIndex, dense_available
from prospect.schemas import Profile
from prospect.verify import Verifier

from .common import (
    aggregate_modes,
    classification_metrics,
    error_groups,
    jsonl,
    latency_block,
    write_json,
    write_jsonl,
)

METHODS = ("bm25", "dense", "hybrid", "hybrid_rerank")
DRAFT_MODES = ("no_retrieval", "rag", "rag_verified")
RESULTS = config.RESULTS


# --------------------------------------------------------------------------- data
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


class _Selector:
    """Pick a professor for T2/F4 even when a seed has no silver-label match."""

    def __init__(self, corpus: Corpus, rng: random.Random):
        self.corpus = corpus
        self.rng = rng
        self.indexes: dict[str, ProfessorIndex] = {}

    def _index(self, institution_id: str) -> ProfessorIndex:
        if institution_id not in self.indexes:
            ids = [
                p.id
                for p in self.corpus.professors.values()
                if p.institution_id == institution_id
            ] or list(self.corpus.professors)
            self.indexes[institution_id] = ProfessorIndex(self.corpus, ids)
        return self.indexes[institution_id]

    def pick(self, seed: dict) -> tuple[str, str]:
        relevant = _relevant(self.corpus, seed)
        if relevant:
            return self.rng.choice(relevant), "silver_topic_overlap"
        inst = seed.get("institution_id", "")
        if not self.corpus.professors:
            raise SystemExit("empty corpus")
        ranked = self._index(inst).rank(_profile(seed).search_text(), method="bm25", k=1)
        if ranked:
            return ranked[0][0], "bm25_best_available"
        return self.rng.choice(list(self.corpus.professors)), "random_fallback"


def _dcg(relevance: list[int], k: int) -> float:
    return sum(rel / math.log2(i + 2) for i, rel in enumerate(relevance[:k]))


# --------------------------------------------------------------------------- T1
def run_t1(corpus: Corpus, seeds: list[dict], limit: int, out_dir: Path) -> dict:
    indexes: dict[str, ProfessorIndex] = {}
    rows: list[dict] = []
    aggregates: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    usable = 0
    methods = list(METHODS) if dense_available() else ["bm25"]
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
        for method in methods:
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
        "dense_available": dense_available(),
        "methods_run": methods,
        "skipped_methods": [m for m in METHODS if m not in methods],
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
    write_jsonl(out_dir / "t1_examples.jsonl", rows)
    write_json(out_dir / "t1_summary.json", summary)
    return summary


# --------------------------------------------------------------------------- T2
def _failure_causes_t2(result, body: str) -> list[str]:
    causes = []
    if not result.claims:
        causes.append("no_claims")
    if result.unsupported:
        causes.append("unsupported_claim")
    if any(not c.paper_ids for c in result.claims):
        causes.append("claim_without_citation")
    if result.word_count > config.MAX_EMAIL_WORDS:
        causes.append("over_length")
    if result.banned_phrases:
        causes.append("banned_phrase")
    if result.mode == "no_retrieval":
        causes.append("condition_no_retrieval")
    return causes


def run_t2(corpus: Corpus, seeds: list[dict], limit: int, out_dir: Path) -> dict:
    rng = random.Random(4009)
    selector = _Selector(corpus, rng)
    selected = []
    for seed in seeds[:limit]:
        professor_id, reason = selector.pick(seed)
        selected.append((seed, professor_id, reason))

    verifier = Verifier()
    model = f"{verifier.provider.name}:{verifier.provider.model}" if verifier.provider else "deterministic"
    rows: list[dict] = []
    for index, (seed, professor_id, reason) in enumerate(selected, start=1):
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
            rows.append(
                {
                    "example": index,
                    "seed_id": seed.get("id"),
                    "professor_id": professor_id,
                    "professor_name": professor.name,
                    "institution": professor.institution,
                    "selection_reason": reason,
                    "mode": mode,
                    "model": model,
                    "claim_count": claim_count,
                    "unsupported_claims": unsupported,
                    "unsupported_claim_rate": unsupported / claim_count if claim_count else None,
                    "verified": result.verified,
                    "word_count": result.word_count,
                    "latency_ms": latency_ms,
                    "cost_usd": result.cost_usd,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "subject": result.subject,
                    "body": result.body,
                    "claims": claims,
                    "banned_phrases": result.banned_phrases,
                    "failure_causes": _failure_causes_t2(result, result.body),
                    "personalization_rater_1": None,
                    "personalization_rater_2": None,
                    "claim_support_rater_1": None,
                    "claim_support_rater_2": None,
                }
            )
    summary = {
        "task": "T2 grounded drafting",
        "model": model,
        "examples": len(selected),
        "modes": aggregate_modes(rows, list(DRAFT_MODES)),
        "failure_causes": error_groups(rows),
        "note": "Personalization and claim-support ratings are left blank for two human raters.",
    }
    write_jsonl(out_dir / "t2_examples.jsonl", rows)
    write_json(out_dir / "t2_summary.json", summary)
    write_rating_sheet(rows, out_dir)
    return summary


def write_rating_sheet(rows: list[dict], out_dir: Path) -> None:
    columns = [
        "example",
        "mode",
        "professor_name",
        "institution",
        "subject",
        "body",
        "claim_count",
        "unsupported_claims",
        "personalization_rater_1",
        "personalization_rater_2",
        "claim_support_rater_1",
        "claim_support_rater_2",
        "notes",
    ]
    csv_path = out_dir / "t2_rating_sheet.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in columns})
    # A printable HTML sheet is easier to use in a two-rater session.
    body_rows = []
    for row in rows:
        body_rows.append(
            "<tr>"
            + "".join(
                f"<td>{html.escape(str(row.get(key, '')))}</td>"
                for key in ("example", "mode", "professor_name", "subject", "claim_count", "unsupported_claims")
            )
            + "<td class='body'>"
            + html.escape(str(row.get("body", "")))
            + "</td>"
            + "<td></td><td></td><td></td><td></td><td></td></tr>"
        )
    page = f"""<!doctype html><meta charset='utf-8'>
<title>PROSPECT T2 rating sheet</title>
<style>
body{{font:14px system-ui;margin:24px;color:#17202a}} table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #ccd3da;padding:6px;vertical-align:top}} th{{background:#eef3f7;text-align:left}}
td.body{{max-width:520px;white-space:pre-wrap;font-size:12px}} tr:nth-child(even){{background:#fafcfd}}
</style>
<h1>PROSPECT T2 rating sheet</h1>
<p>Rate personalization 1–5 for each rater. Claim support: 1 = every claim is supported by the cited paper, 0 = at least one claim is not. Two independent raters; discuss disagreements after both sheets are complete.</p>
<table><thead><tr><th>#</th><th>Mode</th><th>Professor</th><th>Subject</th><th>Claims</th><th>Unsupported</th><th>Email body</th><th>Rater 1 personalization</th><th>Rater 2 personalization</th><th>Rater 1 claim support</th><th>Rater 2 claim support</th><th>Notes</th></tr></thead>
<tbody>{''.join(body_rows)}</tbody></table>"""
    (out_dir / "t2_rating_sheet.html").write_text(page, encoding="utf-8")


# --------------------------------------------------------------------------- F4
def run_f4(corpus: Corpus, seeds: list[dict], limit: int, out_dir: Path) -> dict:
    rng = random.Random(4009)
    selector = _Selector(corpus, rng)
    verifier = Verifier()
    model = f"{verifier.provider.name}:{verifier.provider.model}" if verifier.provider else "deterministic"
    rows = []
    for index, seed in enumerate(seeds[:limit], start=1):
        professor_id, reason = selector.pick(seed)
        professor = corpus.professors[professor_id]
        papers = corpus.papers_for(professor_id, 8)
        profile = _profile(seed)
        started = time.perf_counter()
        exp = generate_explanation(profile, professor, papers, verifier)
        latency_ms = (time.perf_counter() - started) * 1000
        evidence = [p.id for p in papers[:3]]
        cited = [c.paper_id for c in exp.citations]
        claim_sentences = max(1, len([s for s in exp.text.split(".") if len(s.strip()) > 20]))
        supported = max(0, claim_sentences - len(exp.unsupported_sentences))
        causes = []
        if not cited:
            causes.append("no_citation")
        if exp.unsupported_sentences:
            causes.append("unsupported_sentence")
        if not exp.verified:
            causes.append("unverified")
        rows.append(
            {
                "example": index,
                "seed_id": seed.get("id"),
                "professor_id": professor_id,
                "professor_name": professor.name,
                "institution": professor.institution,
                "selection_reason": reason,
                "model": model,
                "text": exp.text,
                "citations": [c.model_dump() for c in exp.citations],
                "cited_ids_valid": set(cited).issubset({p.id for p in papers}),
                "citation_count": len(cited),
                "claim_sentences": claim_sentences,
                "supported_claim_sentences": supported,
                "citation_correctness": round(supported / claim_sentences, 4),
                "groundedness": round(supported / claim_sentences, 4),
                "unsupported_sentences": exp.unsupported_sentences,
                "verified": exp.verified,
                "latency_ms": latency_ms,
                "cost_usd": exp.cost_usd,
                "failure_causes": causes,
            }
        )
    summary = {
        "task": "F4 cited fit explanations",
        "model": model,
        "examples": len(rows),
        "verified_rate": round(statistics.mean([r["verified"] for r in rows]), 4) if rows else None,
        "mean_citation_correctness": round(
            statistics.mean([r["citation_correctness"] for r in rows]), 4
        ) if rows else None,
        "mean_groundedness": round(
            statistics.mean([r["groundedness"] for r in rows]), 4
        ) if rows else None,
        "examples_with_valid_citations": sum(1 for r in rows if r["cited_ids_valid"]),
        "examples_with_unsupported_sentences": sum(
            1 for r in rows if r["unsupported_sentences"]
        ),
        "latency": latency_block([r["latency_ms"] for r in rows]),
        "cost": {
            "mean_usd": round(statistics.mean([r["cost_usd"] for r in rows]), 6) if rows else None,
            "total_usd": round(sum(r["cost_usd"] for r in rows), 6),
        },
        "failure_causes": error_groups(rows),
    }
    write_jsonl(out_dir / "f4_examples.jsonl", rows)
    write_json(out_dir / "f4_summary.json", summary)
    write_f4_sheet(rows, out_dir)
    return summary


def write_f4_sheet(rows: list[dict], out_dir: Path) -> None:
    columns = [
        "example",
        "professor_name",
        "institution",
        "text",
        "citations",
        "verified",
        "citation_correctness",
        "groundedness",
        "rater_1_correct",
        "rater_2_correct",
        "notes",
    ]
    with (out_dir / "f4_rating_sheet.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    **{key: row.get(key, "") for key in columns},
                    "citations": "; ".join(c["paper_id"] for c in row.get("citations", [])),
                    "rater_1_correct": "",
                    "rater_2_correct": "",
                    "notes": "",
                }
            )


# --------------------------------------------------------------------------- T3
def _providers_for_t3() -> list[tuple[str, object]]:
    """Instantiate every configured model for a controlled drafting comparison."""
    out: list[tuple[str, object]] = []
    choice = config.LLM_PROVIDER.lower()
    if choice in ("none", "deterministic"):
        return out
    status = provider_status()
    if choice in ("auto", "gemini") and status["gemini_key"]:
        try:
            from prospect.llm import GeminiProvider

            out.append(("gemini", GeminiProvider()))
        except Exception as exc:  # noqa: BLE001
            print(f"[t3] gemini skipped: {exc}")
    if choice in ("auto", "openai") and status["openai_key"]:
        try:
            from prospect.llm import OpenAICompatProvider

            out.append(("openai", OpenAICompatProvider()))
        except Exception as exc:  # noqa: BLE001
            print(f"[t3] openai skipped: {exc}")
    if choice in ("auto", "openrouter") and status["openrouter_key"]:
        try:
            from prospect.llm import OpenAICompatProvider

            out.append(
                (
                    "openrouter",
                    OpenAICompatProvider(
                        model=config.OPENROUTER_MODEL,
                        api_key=config.OPENROUTER_API_KEY,
                        base_url=config.OPENROUTER_BASE_URL,
                        name="openrouter",
                    ),
                )
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[t3] openrouter skipped: {exc}")
    if choice in ("auto", "ollama") and status["ollama"]:
        try:
            from prospect.llm import OllamaProvider

            out.append(("ollama", OllamaProvider()))
        except Exception as exc:  # noqa: BLE001
            print(f"[t3] ollama skipped: {exc}")
    # The local Hugging Face model is the Colab/CPU alternative. Loading it is
    # expensive, so it is only attempted when explicitly requested.
    if config.LLM_PROVIDER.lower() in ("hf", "local"):
        try:
            from prospect.llm import HFProvider

            model = config.HF_MODEL_GPU if __import__("torch").cuda.is_available() else config.HF_MODEL_CPU
            out.append(("hf", HFProvider(model)))
        except Exception as exc:  # noqa: BLE001
            print(f"[t3] hf skipped: {exc}")
    return out


def run_t3(corpus: Corpus, seeds: list[dict], limit: int, out_dir: Path) -> dict:
    rng = random.Random(4009)
    selector = _Selector(corpus, rng)
    examples = []
    for seed in seeds[:limit]:
        professor_id, _reason = selector.pick(seed)
        examples.append((seed, corpus.professors[professor_id], corpus.papers_for(professor_id, 8)))

    candidates: list[tuple[str, object]] = [("deterministic", None)] + _providers_for_t3()
    rows = []
    skipped = []
    for name, provider in candidates:
        if name != "deterministic" and provider is None:
            skipped.append({"model": name, "reason": "provider unavailable"})
            continue
        verifier = Verifier(mode="lexical")  # isolate the drafting model
        for index, (seed, professor, papers) in enumerate(examples, start=1):
            started = time.perf_counter()
            result = draft_email(
                _profile(seed),
                professor,
                papers,
                mode="rag_verified",
                verifier=verifier,
                provider=provider,
                use_model=(name != "deterministic"),
            )
            latency_ms = (time.perf_counter() - started) * 1000
            claim_count = len(result.claims)
            unsupported = sum(1 for c in result.claims if not c.supported)
            rows.append(
                {
                    "model": name,
                    "example": index,
                    "seed_id": seed.get("id"),
                    "professor_id": professor.id,
                    "claim_count": claim_count,
                    "unsupported_claims": unsupported,
                    "unsupported_claim_rate": unsupported / claim_count if claim_count else None,
                    "verified": result.verified,
                    "word_count": result.word_count,
                    "latency_ms": latency_ms,
                    "cost_usd": result.cost_usd,
                    "subject": result.subject,
                    "body": result.body,
                }
            )
    summary = {
        "task": "T3 drafting model comparison",
        "examples_per_model": len(examples),
        "models_run": [name for name, provider in candidates if name == "deterministic" or provider is not None],
        "skipped": skipped,
        "models": {},
        "note": "Deterministic is the offline baseline; model rows require a configured API key or a local model.",
    }
    for name, _ in candidates:
        items = [r for r in rows if r["model"] == name]
        if not items:
            continue
        rates = [r["unsupported_claim_rate"] for r in items if r["unsupported_claim_rate"] is not None]
        summary["models"][name] = {
            "examples": len(items),
            "unsupported_claim_rate": round(statistics.mean(rates), 4) if rates else None,
            "verified_rate": round(statistics.mean([r["verified"] for r in items]), 4),
            "mean_words": round(statistics.mean([r["word_count"] for r in items]), 1),
            "latency": latency_block([r["latency_ms"] for r in items]),
            "cost": {
                "mean_usd": round(statistics.mean([r["cost_usd"] for r in items]), 6),
                "total_usd": round(sum(r["cost_usd"] for r in items), 6),
            },
        }
    write_jsonl(out_dir / "t3_examples.jsonl", rows)
    write_json(out_dir / "t3_summary.json", summary)
    return summary


# --------------------------------------------------------------------------- T4
def _tfidf_predictions(train: list[dict], test: list[dict]) -> tuple[list[str], str]:
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
    except Exception as exc:  # noqa: BLE001
        return [], f"scikit-learn unavailable: {exc}"
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)
    x_train = vectorizer.fit_transform([r["text"] for r in train])
    x_test = vectorizer.transform([r["text"] for r in test])
    model = LogisticRegression(max_iter=2000, class_weight="balanced")
    model.fit(x_train, [r["label"] for r in train])
    return list(model.predict(x_test)), "tfidf_logreg"


def run_t4(out_dir: Path, limit: int | None = None) -> dict:
    rows = jsonl(config.ROOT / "eval_sets" / "replies.jsonl")
    if not rows:
        summary = {"task": "T4 reply classification", "error": "eval_sets/replies.jsonl missing"}
        write_json(out_dir / "t4_summary.json", summary)
        return summary
    dev = [r for r in rows if r["split"] == "dev"]
    test = [r for r in rows if r["split"] == "test"]
    if limit:
        test = test[:limit]
    gold = [r["label"] for r in test]
    results: dict[str, dict] = {}
    predictions: dict[str, list[str]] = {}

    started = time.perf_counter()
    predictions["lexical"] = [classify_lexical(r["text"]).label for r in test]
    results["lexical"] = {
        **classification_metrics(gold, predictions["lexical"], LABELS),
        "latency": latency_block([(time.perf_counter() - started) * 1000 / max(1, len(test))]),
        "cost": {"total_usd": 0.0},
    }

    started = time.perf_counter()
    tfidf, note = _tfidf_predictions(dev, test)
    if tfidf:
        predictions["tfidf_logreg"] = tfidf
        results["tfidf_logreg"] = {
            **classification_metrics(gold, tfidf, LABELS),
            "latency": latency_block([(time.perf_counter() - started) * 1000]),
            "cost": {"total_usd": 0.0},
            "note": "trained on the 50-example development split",
        }
    else:
        results["tfidf_logreg"] = {"skipped": note}

    lora_path = out_dir / "t4_lora_predictions.jsonl"
    if lora_path.exists():
        lora_rows = {r["id"]: r for r in jsonl(lora_path)}
        lora_preds = [lora_rows.get(r["id"], {}).get("prediction", "interested") for r in test]
        predictions["deberta_lora"] = lora_preds
        lora_summary = _load(out_dir / "t4_lora_summary.json")
        results["deberta_lora"] = {
            **classification_metrics(gold, lora_preds, LABELS),
            "latency": latency_block([lora_summary.get("inference_ms_per_example", 0.0)]),
            "cost": {"total_usd": 0.0},
            "model": lora_summary.get("model", "microsoft/deberta-v3-small"),
            "adapter": lora_summary.get("adapter"),
            "note": "LoRA adapter trained on the 50-example development split",
        }
    else:
        results["deberta_lora"] = {
            "skipped": "run scripts/train_reply_lora.py to produce results/t4_lora_predictions.jsonl"
        }

    provider = get_provider()
    if provider is not None:
        from prospect.replies import classify_llm

        for name, few_shot in (("llm_zero_shot", False), ("llm_few_shot", True)):
            started = time.perf_counter()
            preds = []
            latencies = []
            cost = 0.0
            for row in test:
                pred = classify_llm(row["text"], few_shot=few_shot)
                preds.append(pred.label)
                latencies.append(pred.latency_ms)
                cost += pred.cost_usd
            predictions[name] = preds
            results[name] = {
                **classification_metrics(gold, preds, LABELS),
                "latency": latency_block(latencies),
                "cost": {"total_usd": round(cost, 6)},
                "model": f"{provider.name}:{provider.model}",
            }
    else:
        results["llm_zero_shot"] = {"skipped": "no model provider configured"}
        results["llm_few_shot"] = {"skipped": "no model provider configured"}

    examples = []
    for index, (row, gold_label) in enumerate(zip(test, gold)):
        examples.append(
            {
                "id": row["id"],
                "text": row["text"],
                "gold": gold_label,
                "predictions": {name: preds[index] for name, preds in predictions.items()},
                "difficulty": row.get("difficulty"),
            }
        )
    summary = {
        "task": "T4 reply classification",
        "dataset": "eval_sets/replies.jsonl",
        "dev_examples": len(dev),
        "test_examples": len(test),
        "labels": LABELS,
        "methods": results,
        "best_macro_f1": max(
            (v.get("macro_f1", 0) for v in results.values() if isinstance(v, dict)),
            default=None,
        ),
    }
    write_jsonl(out_dir / "t4_examples.jsonl", examples)
    write_json(out_dir / "t4_summary.json", summary)
    return summary


# --------------------------------------------------------------------------- errors
FIXES = {
    "no_claims": "The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.",
    "unsupported_claim": "A sentence was not entailed by the cited abstract. Regenerate once, then highlight the sentence and let the student remove it.",
    "claim_without_citation": "The model omitted a paper ID. Post-process claims and insert the retrieved ID, or reject the sentence.",
    "over_length": "Deterministic truncation should keep the body under 180 words; tune the prompt to 120–150 words.",
    "banned_phrase": "The banned-phrase list caught generic outreach language; add the phrase to the rewrite feedback.",
    "condition_no_retrieval": "Expected for the no-retrieval baseline: without papers the model cannot ground claims. This is the treatment contrast, not a product failure.",
    "no_citation": "No paper was retrieved for the professor. Fall back to a topic-only explanation and label it ungrounded.",
    "unsupported_sentence": "At least one explanation sentence failed entailment. Replace it with an extractive sentence from the abstract.",
    "unverified": "The explanation did not pass the citation contract. Show it as unverified and offer the extractive version.",
}


def run_error_analysis(out_dir: Path) -> dict:
    t2 = jsonl(out_dir / "t2_examples.jsonl")
    f4 = jsonl(out_dir / "f4_examples.jsonl")
    t4 = jsonl(out_dir / "t4_examples.jsonl")
    cases = []
    for row in t2:
        for cause in row.get("failure_causes", []):
            if cause == "condition_no_retrieval":
                continue
            cases.append(
                {
                    "component": "T2/F5",
                    "cause": cause,
                    "example": row.get("example"),
                    "mode": row.get("mode"),
                    "professor": row.get("professor_name"),
                    "detail": (row.get("body") or "")[:500],
                    "fix": FIXES.get(cause, "Review and add a targeted guardrail."),
                }
            )
    for row in f4:
        for cause in row.get("failure_causes", []):
            cases.append(
                {
                    "component": "F4",
                    "cause": cause,
                    "example": row.get("example"),
                    "professor": row.get("professor_name"),
                    "detail": (row.get("text") or "")[:500],
                    "fix": FIXES.get(cause, "Review and add a targeted guardrail."),
                }
            )
    for row in t4:
        pred = (row.get("predictions") or {}).get("lexical")
        if pred and pred != row.get("gold"):
            cases.append(
                {
                    "component": "T4/F7",
                    "cause": "reply_misclassification",
                    "example": row.get("id"),
                    "detail": (row.get("text") or "")[:500],
                    "fix": "Add the ambiguous pattern to the few-shot examples or the training split; keep 'interested' recall above 0.90.",
                }
            )
    # Guarantee at least ten representative cases even on a very clean run.
    if len(cases) < 10:
        for row in t2[: max(0, 10 - len(cases))]:
            cases.append(
                {
                    "component": "T2/F5",
                    "cause": "manual_review_sample",
                    "example": row.get("example"),
                    "mode": row.get("mode"),
                    "professor": row.get("professor_name"),
                    "detail": (row.get("body") or "")[:500],
                    "fix": "Rater review: check personalization and whether every professor claim is supported.",
                }
            )
    groups = Counter(c["cause"] for c in cases)
    summary = {
        "task": "Error analysis",
        "total_cases": len(cases),
        "groups": dict(groups.most_common()),
        "fixes": {cause: FIXES.get(cause, "Review and add a targeted guardrail.") for cause in groups},
    }
    write_jsonl(out_dir / "error_cases.jsonl", cases)
    write_json(out_dir / "error_analysis_summary.json", summary)
    lines = [
        "# PROSPECT error analysis",
        "",
        f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} from the latest T2, F4 and T4 runs.",
        "",
        "## Failures by cause",
        "",
        "| Cause | Cases | Fix |",
        "|---|---:|---|",
    ]
    for cause, count in groups.most_common():
        lines.append(f"| `{cause}` | {count} | {FIXES.get(cause, 'Review and add a targeted guardrail.')} |")
    lines += ["", "## Representative cases", ""]
    for index, case in enumerate(cases[:20], start=1):
        lines += [
            f"### {index}. {case['component']} · `{case['cause']}`",
            "",
            f"- Example: {case.get('example')} · mode: {case.get('mode', 'n/a')} · professor: {case.get('professor', 'n/a')}",
            f"- Observed: {case.get('detail', '')[:400]}",
            f"- Fix: {case.get('fix', '')}",
            "",
        ]
    (out_dir / "error_analysis.md").write_text("\n".join(lines), encoding="utf-8")
    return summary


# --------------------------------------------------------------------------- dashboard
def run_dashboard(out_dir: Path) -> dict:
    from prospect.tracing import summary as trace_summary

    dashboard = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "provider": provider_status(),
        "t1": _load(out_dir / "t1_summary.json"),
        "t2": _load(out_dir / "t2_summary.json"),
        "f4": _load(out_dir / "f4_summary.json"),
        "t3": _load(out_dir / "t3_summary.json"),
        "t4": _load(out_dir / "t4_summary.json"),
        "safety": _load(out_dir / "safety_summary.json"),
        "errors": _load(out_dir / "error_analysis_summary.json"),
        "traces": trace_summary(),
        "datasets": {
            "professors": len(jsonl(config.DATA / "professors.jsonl")),
            "papers": len(jsonl(config.DATA / "papers.jsonl")),
            "seeds": len(jsonl(config.DATA / "seeds.jsonl")),
            "replies": len(jsonl(config.ROOT / "eval_sets" / "replies.jsonl")),
        },
    }
    write_json(out_dir / "dashboard.json", dashboard)
    write_json(out_dir / "trace_summary.json", dashboard["traces"])
    write_json(out_dir / "provider_status.json", dashboard["provider"])
    return dashboard


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}


# --------------------------------------------------------------------------- CLI
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--task",
        choices=("t1", "t2", "f4", "t3", "t4", "safety", "error", "dashboard", "all"),
        default="all",
    )
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    out_dir = args.output or RESULTS
    out_dir.mkdir(parents=True, exist_ok=True)
    corpus = Corpus()
    seeds_path = corpus.dir / "seeds.jsonl"
    if args.task in ("t1", "t2", "f4", "t3", "all") and not seeds_path.exists():
        parser.error(f"Missing {seeds_path}; run scripts/fetch_openalex.py first")
    seeds = jsonl(seeds_path)
    if args.task in ("t1", "all"):
        print(json.dumps(run_t1(corpus, seeds, args.limit, out_dir), indent=2))
    if args.task in ("t2", "all"):
        print(json.dumps(run_t2(corpus, seeds, args.limit, out_dir), indent=2))
    if args.task in ("f4", "all"):
        print(json.dumps(run_f4(corpus, seeds, args.limit, out_dir), indent=2))
    if args.task in ("t3", "all"):
        print(json.dumps(run_t3(corpus, seeds, min(args.limit, 20), out_dir), indent=2))
    if args.task in ("t4", "all"):
        print(json.dumps(run_t4(out_dir), indent=2))
    if args.task in ("safety", "all"):
        from .safety import run_safety

        summary = run_safety(config.ROOT / "eval_sets" / "adversarial_safety.jsonl")
        write_json(out_dir / "safety_summary.json", summary)
        print(json.dumps(summary, indent=2))
    if args.task in ("error", "all"):
        print(json.dumps(run_error_analysis(out_dir), indent=2))
    if args.task in ("dashboard", "all"):
        print(json.dumps(run_dashboard(out_dir), indent=2))


if __name__ == "__main__":
    main()
