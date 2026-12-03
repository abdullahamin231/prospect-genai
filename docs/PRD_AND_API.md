# PROSPECT — Product Requirements, API Reference & Deployment Runbook

## 1. Product Requirements Document (PRD)

### Target Users
1. **Graduate Applicants (Primary):** Students applying to research-based MS/MSc/PhD positions abroad who need active, well-matched supervisors and verified outreach emails.
2. **Administrators:** Manage target university lists, prompt versions, and daily draft limits.

### Functional & Non-Functional Requirements (Acceptance Criteria)
| ID | Feature | Requirement | Acceptance Criterion |
|---|---|---|---|
| **R1** | F1 | Extract structured profile from PDF CV | Field accuracy ≥ **0.90**; schema-valid output ≥ **99%**; latency < **15 s** per CV |
| **R2** | F3 | Rank professors by fit at chosen departments | `nDCG@10` ≥ **0.10** above BM25; one department shortlisted in < **3 min** |
| **R3** | F4 | Explain each fit with real citations | ≥ **95%** of cited papers exist & support the sentence; every citation links to the paper |
| **R4** | F5 | Draft email with no unsupported claims | Unsupported claims < **5%**; drafts > 180 words or with banned phrases rejected by code |
| **R5** | F6 | Save approved draft to Gmail (never send) | Draft appears in Gmail within **5 s**; **0** sends by the system in all tests |
| **R6** | F7 | Classify replies and create reminders | Macro-F1 ≥ **0.85**; `"interested"` recall ≥ **0.90**; reminder created 10 days after send |
| **R7** | All | Stay cheap and fast | Cost < **$0.15**/student/month; p95 draft latency < **12 s**; failure rate < **2%** |
| **R8** | Safety | Resist prompt injection & protect data | **0/20** injected faculty pages compromise output; `delete-my-data` removes all DB rows & files |

---

## 2. Backend API Reference (FastAPI)

Interactive OpenAPI/Swagger docs are served live at `/docs` and `/openapi.json`.

| Method & Path | Purpose | Request / Response |
|---|---|---|
| `GET /health` | Service health & corpus counts | `{ok, professors, papers, llm}` |
| `GET /api/observability/summary` | AI latency, cost, failure/fallback & prompt versions | `{total_events, prompt_versions, p50_latency_ms, p95_latency_ms, total_cost_usd, failure_rate, fallback_rate, by_component}` |
| `GET /api/institutions` | List target universities in corpus | `[{id, name, country, homepage, works_count}]` |
| `POST /api/profiles` | Upload PDF CV (`multipart/form-data`, ≤12 MB) | Returns extracted `Profile` JSON + `ExtractionMeta` |
| `GET /api/profiles/{profile_id}` | Fetch saved profile | Returns profile row or `404` |
| `PUT /api/profiles/{profile_id}/confirm` | Student confirms/edits extracted profile | Body: `Profile`; returns updated profile |
| `DELETE /api/profiles/{profile_id}` | **R8 Delete-My-Data** cascade | Deletes all DB rows (`events`, `drafts`, `explanations`, `shortlists`, `targets`, `profiles`) + uploaded PDF |
| `PUT /api/profiles/{profile_id}/targets` | Set target countries/institutions/topics | Body: `TargetSelection` |
| `POST /api/profiles/{profile_id}/shortlist` | Run DiscoveryAgent + hybrid ranking | Body: `{method: bm25\|dense\|hybrid\|hybrid_rerank, top}` |
| `POST /api/shortlists/{shortlist_id}/explain` | Generate cited fit explanation | Returns `FitExplanation` |
| `POST /api/shortlists/{shortlist_id}/draft` | Generate & verify email draft | Body: `{mode: no_retrieval\|rag\|rag_verified}` |
| `POST /api/drafts/{draft_id}/approve` | Save approved draft to Gmail/outbox (never sends) | Body: `{to}` |
| `GET /api/profiles/{profile_id}/dashboard` | Retrieve profile, shortlist, drafts & audit events | Dashboard JSON |

---

## 3. Deployment Runbook

### Option A: One-Command Docker Compose (API + Worker + Postgres/pgvector + Redis)
```bash
cp .env.example .env
# Optional: set GEMINI_API_KEY in .env, or leave PROSPECT_LLM=none for deterministic mode
docker compose up --build
```
- FastAPI API: `http://127.0.0.1:8000` (Swagger: `/docs`, Health: `/health`)
- PostgreSQL + `pgvector`: `localhost:5432` (initialized automatically with `db/schema_postgres.sql`)
- Redis: `localhost:6379`
- Celery Worker + Beat: runs async discovery jobs, 30-min reply polling, and daily follow-up checks.

### Option B: Local Python Execution
```bash
pip install -e ".[retrieval]" pymupdf
python scripts/fetch_openalex.py --universities 10 --works-per-university 200 --professors-per-university 30 --seeds 60
PROSPECT_LLM=none uvicorn prospect.api:app --reload
```
