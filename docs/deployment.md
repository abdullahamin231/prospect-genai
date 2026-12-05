# Deployment

## Local development

```bash
# API
python -m venv .venv && source .venv/bin/activate
pip install -e ".[retrieval]"
PROSPECT_LLM=none uvicorn prospect.api:app --reload --port 8000

# Web app (second terminal)
cd web
npm install
cp .env.example .env.local
npm run dev
```

- API docs: <http://127.0.0.1:8000/docs>
- Static demo: <http://127.0.0.1:8000/>
- Next.js app: <http://localhost:3000>

Without Google OAuth credentials the web app offers demo mode at
`/dashboard?demo=1`, backed by the local outbox and deterministic components.

## Docker Compose

```bash
cp web/.env.example web/.env
docker compose up --build
```

The API is on port 8000, the web app on port 3000. `data/` and `results/` are
mounted as volumes so the SQLite database and evaluation dashboard survive
container restarts.

## Google Cloud setup

1. Create a project in Google Cloud Console.
2. Enable the **Gmail API** and **Google Calendar API**.
3. Configure the OAuth consent screen. Add the scopes `gmail.compose`,
   `gmail.readonly`, `calendar.events` (and `openid`, `email`, `profile`).
4. Create an OAuth **Web application** client.
   - Authorized JavaScript origin: `http://localhost:3000` and your deployment URL.
   - Authorized redirect URI: `http://localhost:3000/api/auth/callback/google`
     and `https://your-domain/api/auth/callback/google`.
5. Put the client ID/secret in `web/.env.local` (`GOOGLE_CLIENT_ID`,
   `GOOGLE_CLIENT_SECRET`, `AUTH_SECRET`, `AUTH_URL`).
6. For the API's Gmail/Calendar clients, download the desktop client JSON and
   run the one-time flow:
   ```bash
   export PROSPECT_GMAIL_CREDENTIALS=/path/to/client_secret.json
   python scripts/google_oauth.py          # browser
   python scripts/google_oauth.py --console  # headless
   ```
   This writes `client_secret.token.json` next to the client secret (or
   `$PROSPECT_GOOGLE_TOKEN`). Never commit it.

## Vercel (web) + hosted API

1. Deploy the FastAPI service (Fly.io, Render, Railway, a university VM, or a
   container host). Mount a persistent volume for `data/` and set
   `PROSPECT_CORS_ORIGINS=https://your-app.vercel.app`.
2. Import `web/` as a Vercel project (root directory `web`).
3. Set Vercel environment variables: `AUTH_SECRET`, `AUTH_URL`,
   `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `PROSPECT_API_URL`.
4. Add the Vercel callback URL to the Google OAuth client.
5. Deploy.

The Next.js API proxy forwards the session identity to the API, so the browser
never needs the API URL or the ID token.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `PROSPECT_DB` | `data/prospect.sqlite3` | SQLite path |
| `PROSPECT_DATA` | `data/` | Corpus, uploads, outbox |
| `PROSPECT_RESULTS` | `results/` | Evaluation artifacts |
| `PROSPECT_LLM` | `auto` | `auto`, `gemini`, `openai`, `openrouter`, `anthropic`, `ollama`, `hf`, `none` |
| `GEMINI_API_KEY` | — | Gemini access |
| `PROSPECT_LLM_BASE_URL`, `PROSPECT_LLM_API_KEY`, `PROSPECT_LLM_MODEL` | — | OpenAI-compatible endpoint |
| `PROSPECT_HF_MODEL_GPU` / `_CPU` | Qwen2.5-7B / 0.5B | Local model choice |
| `PROSPECT_GMAIL_CREDENTIALS` | — | OAuth client JSON |
| `PROSPECT_GOOGLE_TOKEN` | — | Optional token path override |
| `PROSPECT_CORS_ORIGINS` | localhost:3000 | Allowed web origins |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | — | Optional tracing export |
| `AUTH_SECRET`, `AUTH_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | — | NextAuth |
| `PROSPECT_API_URL` | `http://127.0.0.1:8000` | API URL used by the Next.js proxy |

## CI

`.github/workflows/ci.yml` runs:

1. Python tests (`pytest`) and the zero-send guard.
2. Web typecheck and production build.
3. Docker builds for both images.

## Troubleshooting

- **`uvicorn` websockets import error**: use `--ws none` (the API has no
  websockets) or upgrade `websockets`.
- **Dense retrieval unavailable**: install the `retrieval` extra; otherwise the
  app falls back to BM25.
- **No model configured**: set `PROSPECT_LLM=none` for deterministic output or
  provide an API key. The UI shows “Offline-safe demo”.
- **Gmail mode is local outbox**: OAuth credentials are missing or the token
  expired; run `scripts/google_oauth.py --check`.
