# Privacy and data handling

PROSPECT handles two kinds of data: public research metadata and private
student data.

## What is stored

| Data | Where | Why |
| --- | --- | --- |
| Pilot corpus (professors, papers, seeds) | `data/*.jsonl` | Public OpenAlex metadata; reproducible offline ranking |
| CV PDF and extracted text | `data/uploads/`, SQLite `profiles` | Build the student profile |
| Structured profile, targets | SQLite | Drive discovery and drafting |
| Shortlist, explanations, drafts, outreach, reminders, events | SQLite | The product workflow and audit trail |
| Demo Gmail/Calendar payloads | `data/outbox/*.json` | Offline mode; clearly marked as not sent |
| Evaluation traces | `results/traces.jsonl` | Latency/cost/failure analysis; prompt/response previews are truncated |

## What is not stored

- No Gmail password or Google password. OAuth tokens live in a local token file
  (`*.token.json`, git-ignored) or an environment-managed secret.
- No unrelated inbox content. The app reads only threads it created, and only
  when the student presses “Sync tracked replies”.
- No payment data.
- CVs and drafts are not used to train any model.

## Google OAuth scopes

| Scope | Why | What it cannot do |
| --- | --- | --- |
| `gmail.compose` | Create drafts | Send mail |
| `gmail.readonly` | Read replies in tracked threads | Modify or delete mail |
| `calendar.events` | Create 10-day follow-up reminders | Read unrelated calendars beyond the event list |

The app explicitly does not request the Gmail send scope.
`scripts/check_no_send.py` enforces this in CI.

## Model providers

When a hosted model is configured, prompt text (CV excerpts, professor paper
abstracts, draft text, reply text) is sent to that provider under its terms.
Local providers (Ollama, HF transformers) keep it on the machine. The provider is
chosen by the deployer via `PROSPECT_LLM`; the product works offline with
deterministic fallbacks.

## Retention and user rights

- Data stays until the student deletes it.
- **Export:** `GET /api/profiles/{id}/export` returns profile, targets,
  shortlist, drafts, outreach and events as JSON; the dashboard links to it.
- **Delete:** `DELETE /api/profiles/{id}` removes the profile, targets,
  shortlist, explanations, drafts, outreach rows, events and uploaded files. The
  UI asks for confirmation.
- Evaluation traces are operational artifacts and can be deleted by removing
  `results/traces.jsonl`.

## Security notes

- API keys and OAuth tokens are read from environment variables or local files
  and are never committed.
- The Next.js app verifies the Google ID token; the FastAPI service accepts the
  forwarded identity and falls back to demo mode only when no identity is
  present.
- CORS is restricted to configured origins (localhost plus `*.vercel.app` by
  default).
- Uploads are limited to 12 MB and validated as PDFs.
- SQLite access is parameterised; no user text is interpolated into SQL.

## Limitations

This is a course project, not a certified production system. A real deployment
should add: encrypted storage, per-user authorization on every API route,
token rotation, rate limiting, audit log retention policy, and a DPIA for the
institution deploying it.
