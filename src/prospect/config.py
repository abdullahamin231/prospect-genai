"""Central configuration for PROSPECT.

Every model name, weight, threshold and price lives here so that the
evaluation harness and the running application use exactly the same values.
Environment variables override the defaults (see .env.example).
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.getenv("PROSPECT_DATA", ROOT / "data"))
RESULTS = Path(os.getenv("PROSPECT_RESULTS", ROOT / "results"))
UPLOADS = Path(os.getenv("PROSPECT_UPLOADS", DATA / "uploads"))
OUTBOX = Path(os.getenv("PROSPECT_OUTBOX", DATA / "outbox"))

for _p in (DATA, RESULTS, UPLOADS, OUTBOX):
    _p.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- application
APP_NAME = "PROSPECT"
APP_TAGLINE = "Evidence-grounded supervisor discovery and outreach"
DB_PATH = Path(os.getenv("PROSPECT_DB", DATA / "prospect.sqlite3"))

# ------------------------------------------------------------------- retrieval
EMBED_MODEL = os.getenv("PROSPECT_EMBED_MODEL", "BAAI/bge-small-en-v1.5")
RERANK_MODEL = os.getenv("PROSPECT_RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
EMBED_DIM = 384
BM25_K1 = 1.5
BM25_B = 0.75
RRF_K = 60
RERANK_TOP = 30
RETRIEVAL_TOP_K = 20

# Final shortlist score: fit dominates, recency and activity break ties.
SCORE_WEIGHTS = {"fit": 0.75, "recency": 0.15, "activity": 0.10}
RECENCY_HALF_LIFE_YEARS = 3.0
ACTIVITY_SATURATION = 200.0  # total OpenAlex works used as a pilot activity proxy

# ------------------------------------------------------------------ generation
# "auto" | "gemini" | "openai" | "openrouter" | "ollama" | "hf" | "none".
# auto tries Gemini, then an OpenAI-compatible endpoint, then Ollama, then the
# local Hugging Face model, then the deterministic extractive writer. Every
# provider is optional; the product must still work offline.
LLM_PROVIDER = os.getenv("PROSPECT_LLM", "auto")
GEMINI_MODEL = os.getenv("PROSPECT_GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

# Any OpenAI-compatible chat-completions endpoint (OpenAI, OpenRouter, vLLM,
# LM Studio, a university gateway). This keeps the comparison harness vendor
# neutral: T3 can point it at gpt-4o-mini or a self-hosted model.
LLM_BASE_URL = os.getenv("PROSPECT_LLM_BASE_URL", "")
LLM_API_KEY = os.getenv("PROSPECT_LLM_API_KEY") or os.getenv("OPENAI_API_KEY", "")
LLM_MODEL = os.getenv("PROSPECT_LLM_MODEL", "gpt-4o-mini")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = os.getenv("PROSPECT_OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
OPENROUTER_MODEL = os.getenv("PROSPECT_OPENROUTER_MODEL", "google/gemini-2.5-flash")

OLLAMA_HOST = os.getenv("PROSPECT_OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("PROSPECT_OLLAMA_MODEL", "qwen2.5:0.5b")

HF_MODEL_GPU = os.getenv("PROSPECT_HF_MODEL_GPU", "Qwen/Qwen2.5-7B-Instruct")
HF_MODEL_CPU = os.getenv("PROSPECT_HF_MODEL_CPU", "Qwen/Qwen2.5-0.5B-Instruct")
HF_MAX_NEW_TOKENS = int(os.getenv("PROSPECT_MAX_NEW_TOKENS", "512"))
LLM_TEMPERATURE = float(os.getenv("PROSPECT_TEMPERATURE", "0.2"))
LLM_TIMEOUT = float(os.getenv("PROSPECT_LLM_TIMEOUT", "90"))
LLM_MAX_RETRIES = int(os.getenv("PROSPECT_LLM_MAX_RETRIES", "2"))

# Prices in USD per million tokens (November 2026 list prices). Local models
# cost 0; unknown models are costed at 0 so an eval never invents a price.
PRICE = {
    "gemini-2.5-flash": {"input": 0.30, "output": 2.50},
    "gemini-2.5-flash-lite": {"input": 0.10, "output": 0.40},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "qwen2.5:7b": {"input": 0.0, "output": 0.0},
    "qwen2.5:0.5b": {"input": 0.0, "output": 0.0},
    "local": {"input": 0.0, "output": 0.0},
}

# ------------------------------------------------------------------ tracing
TRACE_PATH = Path(os.getenv("PROSPECT_TRACE_PATH", RESULTS / "traces.jsonl"))
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_HOST = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")
PROMPT_VERSION = os.getenv("PROSPECT_PROMPT_VERSION", "2026-12-a3")

# ------------------------------------------------------------------- guardrails
MAX_EMAIL_WORDS = 180
MAX_DAILY_DRAFTS = 10
MIN_FIT_SCORE = 0.15
CITATION_RE = r"\[(W\d{6,})\]"

BANNED_PHRASES = [
    "i hope this email finds you well",
    "i am writing to express my interest",
    "i came across your profile",
    "i am reaching out",
    "dear sir/madam",
    "to whom it may concern",
    "i would be honored to",
    "your esteemed",
]

# ------------------------------------------------------------------- evaluation
TEST_PROFILES = 60
CANDIDATES_PER_PROFILE = 30
TEST_EMAILS = 50
DISCOVERY_TASKS = 50
RANDOM_SEED = 4009
