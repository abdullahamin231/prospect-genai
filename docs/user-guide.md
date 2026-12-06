# PROSPECT User Guide

## 1. Start the product

```bash
docker compose up --build
```

Open `http://localhost:3000`. The FastAPI API is at `http://localhost:8000`.

For local development without Docker:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[retrieval]"
PROSPECT_LLM=none uvicorn prospect.api:app --reload --port 8000 --ws none
```

In another terminal:

```bash
cd web
npm install
npm run dev
```

## 2. Complete the workflow

### Upload a CV

1. Open the dashboard.
2. Upload a PDF CV no larger than 12 MB.
3. Review the extracted name, degree, interests, skills, education and publications.
4. Correct any field and confirm the profile.

### Choose targets

Select countries or institutions, a degree goal and an intake term. Add research
topics that describe the work you want to pursue.

### Build a shortlist

Press **Build shortlist**. Open each result to see its fit score and supporting
paper evidence. A lower result may still be relevant if an institution or topic
match is weaker.

### Review evidence and draft

1. Open a shortlisted professor.
2. Review the cited fit explanation.
3. Press **Draft email**.
4. Inspect highlighted claims and unsupported sentences.
5. Edit or regenerate if the interface provides that option.

No draft is sent automatically.

### Approve outreach

Press **Approve draft** only after reviewing the recipient and body. With Gmail
OAuth configured, PROSPECT creates a Gmail draft. Without credentials or in demo
mode, it writes a JSON payload marked `not a sent message` in the local outbox.

### Track replies

After marking outreach sent, press **Sync tracked replies**. PROSPECT reads only
threads associated with its drafts and suggests an intent. Confirm or correct
the suggestion before changing outreach status.

## 3. Export or delete data

Use **Export** to download profile, targets, shortlist, drafts, outreach and
events as JSON. Use **Delete** only after confirmation; this removes the profile
and associated local data and uploads.

## 4. Troubleshooting

| Problem | Resolution |
| --- | --- |
| Upload rejected | Ensure the file is PDF and no larger than 12 MB |
| No shortlist | Check targets and ensure the corpus is populated |
| LLM unavailable | Set `PROSPECT_LLM=none` or configure a provider |
| Gmail remains in local mode | Run the OAuth script and provide credentials/token |
| Web app cannot reach API | Check `PROSPECT_API_URL` and CORS settings |

## 5. Operational runbook

1. Start the API and web containers.
2. Check `http://localhost:8000/health`.
3. Run `PYTHONPATH=src python -m pytest -q`.
4. Run `python scripts/check_no_send.py`.
5. Run `cd web && npm run typecheck && npm run build`.
6. Inspect `results/dashboard.json` and `results/trace_summary.json`.
7. Preserve evaluation data and do not commit OAuth tokens or API keys.
