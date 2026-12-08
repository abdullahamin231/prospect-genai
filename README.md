# PROSPECT

**Evidence-grounded supervisor discovery and outreach.** PROSPECT helps
graduate applicants find research supervisors whose recent work fits theirs,
shows the papers behind every match, and prepares an outreach email in which
every claim about the professor is checked against a real publication. The
student approves every Gmail draft; the product has no send capability.

Built for AI-4009 Generative AI (FAST-NUCES) by **Mishal Fatima (23i-0776)** and
**Abdullah Amin (23i-0691)**, supervised by **Dr. Akhtar Jamil**. Pure Product
track.

## Features

| ID | Feature |
| --- | --- |
| F1 | PDF CV → structured, editable profile (deterministic parser + optional LLM normalisation, Pydantic validation) |
| F2 | Target countries/institutions, degree, intake and topics |
| F3 | Agent-style discovery + hybrid ranking (BM25 + dense RRF, optional reranker) |
| F4 | Cited fit explanations, every professor-work sentence verified |
| F5 | Grounded email drafting with claim extraction, verification and one regeneration |
| F6 | Gmail **draft** creation (never send) or a local outbox payload |
| F7 | Tracked-thread reply reading, five-class reply intent, 10-day Calendar follow-up |
| F8 | Outreach dashboard: status, dates, suggested replies, reminders, export and delete-my-data |

The production frontend is a Next.js 15 app in [`web/`](web/) with Google OAuth.
A zero-build static demo is served by FastAPI at `/`.

## Quick start (local)

Use Python 3.10 or newer.

```bash
cd prospect
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[retrieval]"
python scripts/fetch_openalex.py --quick   # or use the committed pilot data
PROSPECT_LLM=none uvicorn prospect.api:app --reload --port 8000 --ws none
```

Open <http://127.0.0.1:8000> for the static demo and
<http://127.0.0.1:8000/docs> for the API. `PROSPECT_LLM=none` uses deterministic
CV/email fallbacks and avoids downloading a generation model.

### Next.js app

```bash
cd web
npm install
cp .env.example .env.local
npm run dev
```

Open <http://localhost:3000>. Without Google credentials, use
<http://localhost:3000/login> → “Continue in demo mode”.

### With Gemini

```bash
python -m pip install -e ".[retrieval,gemini]"
export GEMINI_API_KEY="your-key"
export PROSPECT_LLM=gemini
uvicorn prospect.api:app --reload --ws none
```

`auto` tries Gemini, an OpenAI-compatible endpoint, Ollama, a local Hugging Face
model, then the deterministic writer. Every provider is optional.

### Gmail and Calendar

Create a Google Cloud OAuth desktop client, enable the Gmail and Calendar APIs,
then:

```bash
python -m pip install -e ".[gmail]"
export PROSPECT_GMAIL_CREDENTIALS="/path/to/client_secret.json"
python scripts/google_oauth.py            # or --console on a headless machine
```

Scopes: `gmail.compose` (drafts only), `gmail.readonly` (tracked replies),
`calendar.events` (follow-up reminders). The app never requests the Gmail send
scope. In demo mode, approval writes a JSON draft to `data/outbox/`; it does not
contact Gmail and does not send mail.

## Evaluation

```bash
PROSPECT_LLM=none PYTHONPATH=src python -m eval.run_eval --task all --limit 60
PYTHONPATH=src python -m pytest -q
```

The extended harness also covers CV extraction, the T1 retrieval study, T5 and
agent safety:

```bash
python eval/build_cv_dataset.py
python -m eval.eval_t1 --limit 60
python -m eval.eval_cv
python -m eval.eval_t5
python -m eval.eval_agent_safety
```

| Task | What it measures |
| --- | --- |
| T1 | Retrieval: BM25 vs dense vs hybrid vs rerank (nDCG@10, MRR, latency) |
| T2 | Drafting: no-retrieval vs RAG vs RAG + verifier (unsupported claims, length, style) |
| F4 | Explanation citation correctness and groundedness |
| T3 | Drafting model comparison (deterministic vs Gemini/OpenAI/Qwen) |
| T4 | Reply classifier: lexical vs TF-IDF vs zero/few-shot LLM vs LoRA DeBERTa |
| error | Failure-cause analysis |
| dashboard | Aggregated `results/dashboard.json` for the UI |

Results and limitations: [`docs/evaluation.md`](docs/evaluation.md). The harness
never invents a metric; unavailable models are recorded as skipped or
deterministic.

## Tests and CI

```bash
PYTHONPATH=src python -m pytest -q
python scripts/check_no_send.py
cd web && npm run typecheck && npm run build
```

`.github/workflows/ci.yml` runs the Python tests, the zero-send guard, the web
typecheck/build and both Docker builds.

## Docker

```bash
docker compose up --build
```

This starts FastAPI (`http://127.0.0.1:8000`), PostgreSQL 16 with `pgvector` (`db/schema_postgres.sql`), Redis, and the Celery worker + beat scheduler. The static demo is on port 8000 and the Next.js app on port 3000. See [`docs/deployment.md`](docs/deployment.md) for Vercel + hosted API deployment.

T1 uses exact OpenAlex topic-ID overlap within an institution as a reproducible
silver label. It is a proxy for human relevance judgments, not a substitute for
them. T2 saves the three drafting conditions and leaves two personalization
rating fields blank in `results/t2_examples.jsonl` for human review. Summaries
are written under `results/`.

## Documentation

- [docs/README.md](docs/README.md) — documentation index
- [docs/architecture.md](docs/architecture.md) — components, data flow, design decisions
- [docs/evaluation.md](docs/evaluation.md) — T1–T4, F4, latency/cost, error analysis
- [docs/model-card.md](docs/model-card.md) — models, intended use, risks
- [docs/privacy.md](docs/privacy.md) — data handling, OAuth scopes, deletion
- [docs/deployment.md](docs/deployment.md) — local, Docker, Vercel, Google Cloud
- [docs/demo-paper.md](docs/demo-paper.md) — system demonstration paper
- [docs/PROSPECT-System-Demonstration-Paper.pdf](docs/PROSPECT-System-Demonstration-Paper.pdf) — IEEE-style 4-page system demonstration paper
- [docs/pitch.md](docs/pitch.md) — investor pitch outline
- [docs/usability-study.md](docs/usability-study.md) — SUS protocol (8 participants pending)
- [docs/rating-protocol.md](docs/rating-protocol.md) — two-rater protocol
- [docs/ai-tool-declaration.md](docs/ai-tool-declaration.md) — AI tool declaration
- [docs/product-requirements.md](docs/product-requirements.md) — requirements and acceptance criteria
- [docs/user-guide.md](docs/user-guide.md) — end-user guide and runbook
- [docs/safety-evaluation.md](docs/safety-evaluation.md) — safety and robustness suite

## API

Interactive docs at `/docs`. Main routes:

- `POST /api/profiles` (multipart PDF upload)
- `PUT /api/profiles/{id}/confirm`
- `PUT /api/profiles/{id}/targets`
- `POST /api/profiles/{id}/shortlist`
- `POST /api/shortlists/{id}/explain`
- `POST /api/shortlists/{id}/draft`
- `POST /api/drafts/{id}/approve` (creates a draft; never sends)
- `POST /api/outreach/{id}/sent` (creates the 10-day reminder)
- `POST /api/profiles/{id}/sync-replies`
- `POST /api/outreach/{id}/confirm-reply`
- `GET /api/profiles/{id}/dashboard`
- `GET /api/profiles/{id}/export`
- `DELETE /api/profiles/{id}`
- `GET /api/eval/summary`

## Repository layout

```
src/prospect/     FastAPI product code (F1–F8)
eval/             T1–T4, F4, error analysis, dashboard
scripts/          corpus fetch, reply dataset, LoRA, OAuth, zero-send check
static/           zero-build demo UI
web/              Next.js production frontend
tests/            pytest API/quality tests
docs/             Assignment 4 documentation
results/          evaluation summaries and rating sheets
data/             frozen pilot corpus + local SQLite/outbox (git-ignored)
```

## Data and privacy

The corpus is public OpenAlex metadata (CC0). CVs, drafts and outreach are
stored locally in SQLite; they are never used for training. Users can export or
delete all their data from the dashboard. See
[`docs/privacy.md`](docs/privacy.md).
