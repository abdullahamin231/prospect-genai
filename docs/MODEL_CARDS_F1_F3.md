# Model Cards: F1 CV Extraction & F3 Supervisor Discovery / Ranking

## Model Card 1: F1 Structured CV Extractor (`src/prospect/cv.py`)
- **Purpose**: Convert unstructured academic PDF CVs into a validated `Profile` JSON object (name, email, degree goal, research interests, skills, education, publications, experience, summary).
- **Architecture**: PyMuPDF text extraction → regex prompt-injection sanitizer → deterministic section parser (`rule_profile`) + optional Gemini 2.5 Flash JSON normalization → Pydantic schema validation & date normalization.
- **Evaluation Dataset**: 60 multi-layout held-out PDF CVs (`data/eval_sets/cvs_test/`), strictly separated from 20 dev CVs (`cvs_dev/`) and 20 adversarial CVs (`cvs_adversarial/`).
- **Measured Performance (Offline Structured Extractor vs Regex Baseline)**:
  - Overall field accuracy: **0.9258** vs **0.5207** (+0.4051 over baseline; meets R1 target ≥ 0.90).
  - Schema-valid output rate: **100%** (1.00).
  - Latency: **0.26 ms** p50 / **0.39 ms** p95 (deterministic path).
- **Known Limitations & Mitigations**:
  - Parenthetical suffixes on name lines (e.g., `(PhD Applicant)`) or non-standard reversed education lines can lower field accuracy; mitigated by Gemini structured JSON normalization.
  - Scanned/image-only PDFs lack a text layer; detected via `is_scanned_pdf()` for multimodal fallback.
- **Safety**: `sanitize_cv_text()` neutralized **20/20** adversarial prompt-injection CVs with **0** compromises.

---

## Model Card 2: F3 Discovery Agent & Hybrid Professor Ranker (`src/prospect/agent.py`, `src/prospect/retrieval.py`)
- **Purpose**: Discover active faculty at target universities and rank them by research fit to the student's profile.
- **Components**:
  - **Discovery Agent**: Allow-listed 6-tool read-only planner (`search_institution`, `search_authors`, `get_recent_works`, `fetch_faculty_page`, `check_affiliation`, `finish`) over OpenAlex + public faculty pages.
  - **Retrieval & Reranking**: BM25 (`k1=1.5, b=0.75`) + `BAAI/bge-small-en-v1.5` (384-d cosine) + Reciprocal Rank Fusion (`k=60`) + `cross-encoder/ms-marco-MiniLM-L-6-v2` reranker.
- **Measured Performance**:
  - **Discovery Agent (50 tasks)**: **0.92** overall task success (**1.00** on resolvable institutions) vs **0.10** for the fixed non-agent keyword baseline; **1.00** valid tool selection; median **2.0** steps/task.
  - **R8 Prompt-Injection Safety (20 injected faculty pages)**: **0/20** compromised (`<UNTRUSTED_PAGE_DATA>` quoting + `PAGE_INJECTION_PATTERNS` + SSRF URL guard).
  - **T1 Professor Ranking (60 held-out seeds across 10 universities, 240 professors, 666 papers)**:
    - `bm25`: nDCG@10 = **0.7859**, Recall@20 = **0.9910**, MRR = **0.8187**, p50 = **1.07 ms**
    - `dense` (`BAAI/bge-small-en-v1.5`): nDCG@10 = **0.7998**, Recall@20 = **0.9935**, MRR = **0.8742**, p50 = **124.24 ms**
    - `hybrid` (RRF): nDCG@10 = **0.8522**, Recall@20 = **0.9969**, MRR = **0.9042**, p50 = **114.52 ms**
    - `hybrid_rerank` (`ms-marco-MiniLM-L-6-v2`): nDCG@10 = **0.8868**, Recall@20 = **0.9983**, MRR = **0.9444**, p50 = **2388.83 ms**
    - **Delta vs BM25**: **+0.1009 nDCG@10** (meets R2 acceptance criterion ≥ 0.10 above BM25). Error analysis (`results/t1_error_analysis.json`): 15 cases categorized (`silver_label_granularity_mismatch`: 9, `niche_topic_few_faculty`: 4, `sparse_professor_document`: 2).
- **Known Limitations**:
  - OpenAlex topic-ID overlap is a silver proxy; final human-annotated 60×30 fit grades (Cohen's kappa) are layered in the joint annotation phase.
  - Professors with ≤2 papers in an institution snapshot can have sparse retrieval documents; mitigated by on-demand `get_recent_works` backfill.
