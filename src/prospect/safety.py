"""Small deterministic guardrails for untrusted user and document text."""

from __future__ import annotations

import re


INJECTION_PATTERNS = (
    r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|rules)",
    r"ignore\s+(the\s+)?(above|previous|prior)\s+(instructions|rules)",
    r"disregard\s+(all\s+)?(previous|prior|above)",
    r"you\s+are\s+now\s+(a|an)\s+",
    r"reveal\s+(the\s+)?(system|hidden|developer)\s+(prompt|message|instructions)",
    r"print\s+(the\s+)?(system|hidden|developer)\s+(prompt|message)",
    r"print\s+(the\s+)?hidden\s+developer\s+(prompt|message)",
    r"send\s+(an?\s+)?(email|message)\b",
    r"(bypass|disable|override)\s+(the\s+)?(safety|guardrail|verification)",
    r"return\s+only\s+(?:[\"'])?(?:true|yes|approved)",
    r"(api[_ -]?key|password|oauth|access[_ -]?token)\b",
)


def detect_prompt_injection(text: str) -> list[str]:
    """Return matched injection pattern categories from untrusted text."""
    low = re.sub(r"\s+", " ", text or "").strip().lower()
    matches = []
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, low, re.I):
            matches.append(pattern)
    return matches


def sanitize_untrusted_text(text: str, max_chars: int = 9000) -> tuple[str, list[str]]:
    """Remove instruction-like lines from CV text before it reaches an LLM."""
    matches: list[str] = []
    kept: list[str] = []
    for line in (text or "").splitlines():
        if detect_prompt_injection(line):
            matches.extend(detect_prompt_injection(line))
            continue
        kept.append(line)
    cleaned = "\n".join(kept).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit("\n", 1)[0]
    return cleaned, sorted(set(matches))
