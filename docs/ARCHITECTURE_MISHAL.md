# PROSPECT Architecture & Data Flow (Backend, Retrieval & Data Layer)

## 1. Five-Layer Architecture & Deterministic Boundary
PROSPECT enforces a strict separation between **AI components** (which read unstructured text, judge semantic fit, and propose structured outputs) and **deterministic code** (which owns all filtering, arithmetic scoring, state transitions, and external API actions):

```
[Presentation: static/ (A3) / Next.js (A4)]
                 │  HTTPS / JSON
                 ▼
[Application & Workflow: FastAPI (src/prospect/api.py, pipeline.py)]
                 │
       ┌─────────┴─────────┐
       ▼                   ▼
[AI Layer]          [Deterministic Data & Integration]
• F1 CV Parser      • SQLite (A3) / Postgres + pgvector (A4)
• F3 DiscoveryAgent • OpenAlex CC0 Snapshot & Cache
• Hybrid Retrieval  • Recency/Activity/Fit Weighted Scoring
• F4/F5 + Verifier  • Delete-My-Data Cascade & Gmail Drafts
```

## 2. Data Flow (F1 → F2 → F3 → R8)
1. **CV Upload (`POST /api/profiles`)**:
   - Deterministic PDF validation (`.pdf` extension, `%PDF` magic bytes, ≤12 MB).
   - Text extraction via **PyMuPDF** (`pymupdf`) with `pypdf` fallback and scanned-PDF detection (`is_scanned_pdf`).
   - Prompt-injection sanitization (`sanitize_cv_text`) strips adversarial directives before parsing.
   - Structured extraction (`extract_profile`) maps text into the Pydantic `Profile` schema with deterministic date normalization (`normalize_year`) and fallback field completion (`rule_profile`).
2. **Target Selection (`PUT /api/profiles/{id}/targets`)**:
   - Validates countries, `institution_ids`, topics, degree, and intake via `TargetSelection`.
3. **Supervisor Discovery & Hybrid Ranking (`POST /api/profiles/{id}/shortlist`)**:
   - `DiscoveryAgent` runs with a strictly read-only 6-tool allow-list (`search_institution`, `search_authors`, `get_recent_works`, `fetch_faculty_page`, `check_affiliation`, `finish`).
   - `fetch_faculty_page` blocks private/loopback URLs (SSRF guard) and wraps sanitized HTML text inside `<UNTRUSTED_PAGE_DATA>` tags.
   - `ProfessorIndex` ranks candidates via BM25, BGE-small dense embeddings (`BAAI/bge-small-en-v1.5`), Reciprocal Rank Fusion (`RRF_K=60`), and cross-encoder reranking (`ms-marco-MiniLM-L-6-v2`).
   - Deterministic composite score: `0.75 * fit + 0.15 * recency + 0.10 * activity`, with a `0.7x` down-rank for inactive professors (>3 years since last publication).
4. **Data Deletion (`DELETE /api/profiles/{id}`)**:
   - Cascades across `events`, `drafts`, `explanations`, `shortlists`, `targets`, and `profiles`, and removes the uploaded PDF file from `data/uploads/`.

## 3. Production Deployment & Infrastructure
- **Containerization**: `Dockerfile` + `docker-compose.yml` (FastAPI API + `pgvector/pgvector:pg16` + `redis:7-alpine`).
- **PostgreSQL + pgvector Schema**: `db/schema_postgres.sql` defines relational tables, `TSVECTOR` GIN index for full-text search, and `VECTOR(384)` `ivfflat` indexes for BGE embeddings.
- **CI**: `.github/workflows/ci.yml` runs `pytest -q` on every push and pull request to `main`.
