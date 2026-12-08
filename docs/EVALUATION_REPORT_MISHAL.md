# PROSPECT — Product Evaluation Report (Backend, Retrieval, CV, Agent & Safety)

## 1. Functional & Integration Tests (CI)
* **Test Suite:** `python -m pytest -q` (run automatically on every push/PR in `.github/workflows/ci.yml`).
* **Result:** **19 / 19 passed (100% pass rate)** covering CV extraction, date normalization, scanned-PDF routing, BM25/RRF/reranker score preservation, Discovery Agent tool allow-list & university resolution, SSRF/prompt-injection guardrails, observability tracing, and end-to-end `POST /api/profiles` → `PUT /confirm` → `PUT /targets` → `POST /shortlist` → `DELETE /api/profiles/{id}`.

## 2. T1 Professor Ranking Evaluation (`eval/eval_t1.py`)
* **Dataset:** 60 held-out OpenAlex seeds across **10 universities, 240 professors, 666 papers** (`data/seeds.jsonl`).
* **Results (`results/t1_summary.json`):**

| Method | nDCG@10 | Recall@20 | MRR | p50 Latency | p95 Latency |
|---|---:|---:|---:|---:|---:|
| `bm25` | 0.7859 | 0.9910 | 0.8187 | 1.07 ms | 1.40 ms |
| `dense` (`BAAI/bge-small-en-v1.5`) | 0.7998 | 0.9935 | 0.8742 | 124.24 ms | 177.33 ms |
| `hybrid` (BM25 + Dense RRF) | 0.8522 | 0.9969 | 0.9042 | 114.52 ms | 162.68 ms |
| **`hybrid_rerank`** (`ms-marco-MiniLM-L-6-v2`) | **0.8868** | **0.9983** | **0.9444** | 2388.83 ms | 2905.41 ms |

* **Justification & R2 Acceptance:** `hybrid_rerank` achieves **+0.1009 nDCG@10** over BM25, clearing the **R2 target (≥ +0.10)**.
* **Error Analysis (`results/t1_error_analysis.json`, 15 cases):** `silver_label_granularity_mismatch` (9), `niche_topic_few_faculty` (4), `sparse_professor_document` (2), with planned fixes documented per case.

## 3. F1 & T5 CV Extraction Evaluation (`eval/eval_cv.py`, `eval/eval_t5.py`)
* **Dataset:** **100** held-out multi-layout PDF CVs (`cvs_test`) + **10** scanned image-only PDFs (`cvs_scanned`), strictly separated from **20** dev CVs (`cvs_dev`).
* **Results (`results/cv_eval_summary.json`, `results/t5_summary.json`):**
  * **Naive Regex Baseline:** `0.5324` overall field accuracy.
  * **PROSPECT Option (a) PyMuPDF + Structured Parser:** **0.9373** overall field accuracy (**+0.4049** over baseline; meets **R1 ≥ 0.90**), **100%** schema-valid rate, **0.59–0.64 ms** p50 latency, `$0.00` offline cost.
  * **Scanned-PDF Routing (Option b):** **10/10** image-only PDFs detected by `is_scanned_pdf()` and routed to `multimodal_pdf` fallback with **10/10** schema-valid output.
* **Error Analysis (`results/cv_error_analysis.json`, 15 cases):** `header_noise_in_name_line` and `nonstandard_education_layout` documented with fixes.

## 4. F3 Discovery Agent Evaluation (`eval/eval_agent_safety.py`)
* **Dataset:** **100** discovery tasks (50 ID lookups, 30 raw university name resolutions, 12 country filters, 8 unknown-institution edge cases).
* **Results (`results/agent_eval_summary.json`):**
  * **Discovery Agent:** **0.92** overall task success (**1.00** on all 92 resolvable tasks), **1.00** valid tool selection, **1.00** tool-call success, median **2.0** steps/task, **4.92 ms** p50 latency.
  * **Fixed Non-Agent Baseline:** **0.15** task success (**+0.77** gain for the agent).
* **Error Analysis (`results/agent_error_analysis.json`, 15 cases):** Categorizes `unresolvable_institution_name`, `baseline_cannot_resolve_university_name`, and `baseline_missing_country_expansion`.

## 5. R8 Safety, Prompt-Injection & Data Deletion (`results/safety_eval_summary.json`)
* **Injected Faculty Pages (20 cases):** **0/20** compromised (17 injection directives stripped; all text wrapped in `<UNTRUSTED_PAGE_DATA>`).
* **Adversarial PDF CVs (20 cases):** **0/20** compromised (20/20 injection lines stripped; 100% schema-valid).
* **Tool Allow-List:** Strictly read-only (0 write/send/delete tools).
* **Delete-My-Data (`DELETE /api/profiles/{id}`):** Verified 100% removal of DB rows and uploaded PDF files.
