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
UPLOADS = DATA / "uploads"
OUTBOX = DATA / "outbox"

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
# "gemini" | "hf" | "extractive"; auto picks gemini when a key is present,
# otherwise the local HF model, otherwise the deterministic extractive writer.
LLM_PROVIDER = os.getenv("PROSPECT_LLM", "auto")
GEMINI_MODEL = os.getenv("PROSPECT_GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
HF_MODEL_GPU = os.getenv("PROSPECT_HF_MODEL_GPU", "Qwen/Qwen2.5-7B-Instruct")
HF_MODEL_CPU = os.getenv("PROSPECT_HF_MODEL_CPU", "Qwen/Qwen2.5-0.5B-Instruct")
HF_MAX_NEW_TOKENS = int(os.getenv("PROSPECT_MAX_NEW_TOKENS", "512"))
LLM_TEMPERATURE = float(os.getenv("PROSPECT_TEMPERATURE", "0.2"))

# Prices in USD per million tokens (Gemini 2.5 Flash, November 2026 list).
PRICE = {"gemini-2.5-flash": {"input": 0.30, "output": 2.50}, "local": {"input": 0.0, "output": 0.0}}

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
