# System Demonstration Paper — Backend, Retrieval, Agent & Safety Sections (Mishal Fatima)

## System Overview and Architecture
PROSPECT is organized into five layers: (1) a web frontend, (2) a FastAPI application and Celery/Redis worker layer, (3) an AI layer (CV document pipeline, Discovery Agent, hybrid retrieval, and grounded generation + claim verifier), (4) external scholarly and workspace integrations (OpenAlex CC0 API, public faculty pages, Gmail, Google Calendar), and (5) relational/vector storage (`SQLite` in local CI; `PostgreSQL + pgvector` in Docker/Supabase) paired with structured observability (`data/traces.jsonl` and Langfuse).

A core architectural invariant governs the system: **AI components only read unstructured inputs, judge semantic similarity, and propose schema-validated text, while deterministic code owns all filtering, arithmetic scoring, date normalization, database mutations, and external mailbox actions.**

## AI Components and Justification
* **F1 Structured CV Pipeline (`src/prospect/cv.py`):** Digital PDFs are parsed with PyMuPDF (`pymupdf`) with `pypdf` fallback, sanitized against embedded prompt injections (`sanitize_cv_text`), and normalized into a Pydantic `Profile` schema with deterministic year extraction. When `is_scanned_pdf()` detects an image-only scan lacking a text layer, `extract_profile_from_pdf()` routes the document to a multimodal PDF fallback (T5 Option b).
* **F3 Discovery Agent (`src/prospect/agent.py`):** Because university department structures and OpenAlex records vary, a tool-using agent selects among six strictly read-only, allow-listed tools (`search_institution`, `search_authors`, `get_recent_works`, `fetch_faculty_page`, `check_affiliation`, `finish`). Public web pages fetched via `fetch_faculty_page` pass SSRF URL validation and HTML/injection sanitization, and are wrapped in `<UNTRUSTED_PAGE_DATA>` tags.
* **Hybrid Retrieval & Reranking (`src/prospect/retrieval.py`):** Candidate professors are ranked by combining lexical BM25 (`k1=1.5, b=0.75`) and dense `BAAI/bge-small-en-v1.5` cosine similarity via Reciprocal Rank Fusion (`k=60`), followed by a `cross-encoder/ms-marco-MiniLM-L-6-v2` reranker. Deterministic code then computes the final composite score (`0.75 * fit + 0.15 * recency + 0.10 * activity`) and down-ranks inactive authors (>3 years without publication) by `0.7x`.

## Evaluation Summary (Retrieval, CV Extraction, Discovery Agent & Safety)
Across a 10-university OpenAlex corpus (240 professors, 666 papers, 60 held-out test seeds):
* **T1 Professor Ranking:** `hybrid_rerank` achieved **0.8868 nDCG@10**, **0.9983 Recall@20**, and **0.9444 MRR**, outperforming BM25 (**0.7859 nDCG@10**) by **+0.1009** and justifying the two-stage retrieval + cross-encoder pipeline.
* **F1 & T5 CV Extraction (100 digital + 10 scanned CVs):** Option (a) achieved **0.9373** field accuracy (**100%** schema-valid, **0.64 ms** p50) versus **0.5324** for a naive regex baseline, while **10/10** scanned PDFs were routed to the multimodal fallback.
* **F3 Discovery Agent (100 tasks):** Achieved **0.92** overall task success (**1.00** on resolvable tasks, median **2.0** steps) versus **0.15** for a fixed non-agent keyword baseline.
* **R8 Safety:** **0/20** prompt-injected faculty pages and **0/20** adversarial CVs compromised agent behavior or schema outputs, and `DELETE /api/profiles/{id}` removed all database rows and uploaded PDFs.
