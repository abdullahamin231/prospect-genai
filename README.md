# PROSPECT

PROSPECT helps graduate applicants discover research supervisors, inspect the
papers behind a match, and prepare a checked outreach email. The current demo
implements the F1–F6 path: CV profile, target selection, ranking, cited fit
explanations, grounded email drafting, and a user-approved Gmail draft. It never
sends email automatically.

## Run the local demo

Use Python 3.10 or newer. The small pilot fetch uses the first two universities
and is intended to make the first run quicker than the full 10-university
snapshot.

```bash
cd prospect
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[retrieval]"
python scripts/fetch_openalex.py --quick
PROSPECT_LLM=none uvicorn prospect.api:app --reload
```

Open <http://127.0.0.1:8000>. `PROSPECT_LLM=none` uses deterministic CV and
email fallbacks and avoids downloading a generation model. The retrieval extra
installs Sentence Transformers for dense search and cross-encoder reranking;
the first ranking request downloads the configured models if they are not
already cached.

For model-generated profile extraction, explanations, and drafts, install the
Gemini extra and provide a key:

```bash
python -m pip install -e ".[retrieval,gemini]"
export GEMINI_API_KEY="your-key"
export PROSPECT_LLM=gemini
uvicorn prospect.api:app --reload
```

Without a Gemini key, `auto` tries the configured Hugging Face model and then
falls back to deterministic output if the model cannot load. To use Gmail,
create an OAuth desktop client in Google Cloud and run the one-time OAuth
command. Install the integration extra, then authorize the desktop client:

```bash
python -m pip install -e ".[gmail]"
export PROSPECT_GMAIL_CREDENTIALS="/path/to/client_secret.json"
python scripts/gmail_oauth.py
```

In the default demo mode, approval writes a JSON draft to `data/outbox/`; it
does not contact Gmail and does not send mail.

## Pilot data and evaluation

`scripts/fetch_openalex.py` downloads a CC0 OpenAlex snapshot. Use `--quick` for
two universities, or omit it for the full default corpus. The collection makes
network requests and can take several minutes. It writes generated data under
`data/`, which is ignored by Git.

Run the full evaluation suite after fetching the corpus:

```bash
python eval/build_cv_dataset.py
python -m eval.eval_t1 --limit 60
python -m eval.eval_cv
python -m eval.eval_t5
python -m eval.eval_agent_safety
python -m pytest -q
```

## Run with Docker Compose (API + Worker + Postgres/pgvector + Redis)

```bash
docker compose up --build
```

This starts FastAPI (`http://127.0.0.1:8000`), PostgreSQL 16 with `pgvector` (`db/schema_postgres.sql`), Redis, and the Celery worker + beat scheduler.

T1 uses exact OpenAlex topic-ID overlap within an institution as a reproducible
silver label. It is a proxy for human relevance judgments, not a substitute for
them. T2 saves the three drafting conditions and leaves two personalization
rating fields blank in `results/t2_examples.jsonl` for human review. Summaries
are written under `results/`.

## API

The FastAPI app exposes interactive docs at `/docs`, health at `/health`, and
the demo UI at `/`. The main workflow routes are:

- `POST /api/profiles` (multipart PDF upload)
- `PUT /api/profiles/{id}/confirm`
- `PUT /api/profiles/{id}/targets`
- `POST /api/profiles/{id}/shortlist`
- `POST /api/shortlists/{id}/explain`
- `POST /api/shortlists/{id}/draft`
- `POST /api/drafts/{id}/approve` (creates a draft; never sends)
