# Architecture

## Overview

PROSPECT is a two-tier web product:

```
Browser
  │
  ├── Next.js 15 app (web/)            ← Google OAuth, UI, API proxy
  │      └── /api/proxy/*  ──────────┐
  │                                 │
  └── FastAPI service (src/prospect) ◄┘
         ├── F1 CV extraction        (cv.py)
         ├── F2 targets              (pipeline.py, db.py)
         ├── F3 discovery + ranking  (agent.py, retrieval.py, rerank.py, corpus.py)
         ├── F4 cited explanations   (explain.py, verify.py)
         ├── F5 drafting             (draft.py, verify.py, llm.py)
         ├── F6 Gmail drafts         (gmail.py)
         ├── F7 reply + reminders    (replies.py, gmail.py, calendar.py)
         ├── F8 dashboard            (db.py, pipeline.py)
         └── tracing + evaluation    (tracing.py, eval/)
```

The static demo (`static/`) is a zero-build version of the same workflow and is
served by FastAPI at `/`. The Next.js app in `web/` is the production frontend.

## Data model

SQLite (`data/prospect.sqlite3`) with WAL mode and small additive migrations:

- `users` → `profiles` (CV text, structured profile JSON, extraction metadata)
- `targets` (countries, institutions, topics, degree, intake)
- `shortlists` (ranked professor snapshot, score components, method)
- `explanations` (text, citations, verification flags, latency, cost)
- `drafts` (subject, body, claims, unsupported count, Gmail receipt)
- `outreach` (draft → professor → status → sent/follow-up/reply dates → next action)
- `events` (append-only audit trail)

The corpus itself is frozen JSONL (`data/professors.jsonl`, `data/papers.jsonl`,
`data/seeds.jsonl`) so rankings and evaluations are reproducible without network
access.

## AI components

| Component | Technique | Why |
| --- | --- | --- |
| CV → profile (F1) | Deterministic section parser + optional LLM JSON normalisation, Pydantic validation | Works offline; a model improves messy CVs but cannot invent fields because rules fill gaps and the schema rejects malformed output |
| Discovery (F3) | Agent-style tool loop over corpus queries | The assignment asks for an agentic workflow; the loop is bounded and every step is traced |
| Ranking (F3) | BM25 + dense embeddings + reciprocal-rank fusion, optional cross-encoder rerank | T1 compares the alternatives; the reranker is dropped when it does not pay for its latency |
| Fit explanation (F4) | RAG over the professor's papers + claim verification | Every sentence about the professor must cite a supplied paper |
| Drafting (F5) | RAG prompt + claim extraction + verifier + at most one regeneration | The verifier, not the model, decides whether a claim is supported |
| Reply intent (F7) | Lexical baseline, zero/few-shot LLM, LoRA DeBERTa-v3-small | T4 compares cost, accuracy and data requirements |
| Follow-up (F7) | Deterministic 10-day Calendar event after the student marks a draft sent | Reminders should not depend on a model |

## Guardrails

1. **No send capability.** The Gmail OAuth scopes are `gmail.compose` and
   `gmail.readonly`; the code has no send call. `scripts/check_no_send.py` fails
   CI if one appears.
2. **Citations only from supplied evidence.** Claims are extracted only for
   professor-work sentences, and citation IDs are filtered against the retrieved
   papers before verification.
3. **The model does not own the decision.** Length limits, banned phrases,
   citation extraction, support decisions and regeneration are deterministic
   code around the model.
4. **Human confirmation.** Reply classification and status changes are
   suggestions until the student confirms them.
5. **Least-privilege integrations.** Gmail reads only tracked threads; Calendar
   creates only follow-up events.

## Provider abstraction

`llm.py` exposes one `generate(prompt, system, max_tokens, json_mode)` contract
for Gemini, OpenAI-compatible endpoints (OpenAI, OpenRouter, vLLM, LM Studio),
Anthropic, Ollama and local Hugging Face transformers (4-bit on GPU). If no
provider is available, deterministic extractive writers keep the product usable.
This is what lets the same evaluation harness run on a laptop, a T4 Colab
runtime, or a hosted API without changing product code.

## Frontend

- **Static demo** (`static/`): vanilla HTML/CSS/JS, no build step, served by
  FastAPI. Used for the A3 demo and quick offline checks.
- **Next.js app** (`web/`): App Router, NextAuth v5 Google provider, a catch-all
  API proxy that forwards the session identity to FastAPI, a dashboard with the
  full F1–F8 workflow, claim-highlighted draft preview and evaluation view.
  When Google OAuth is not configured it offers a demo mode backed by the local
  outbox.

## Deployment

See [deployment.md](deployment.md). The API runs as a container or a Python
service; the web app runs on Vercel or as a standalone Next.js container. SQLite
and the corpus are mounted as volumes.
