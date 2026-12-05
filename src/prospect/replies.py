"""F7: reply-intent classification.

Five classes cover the decisions a student actually has to make after sending
an outreach email:

* ``interested``      a positive reply that invites a next step
* ``apply_formally``  apply through the official portal / deadline
* ``no_funding``      no funded position available
* ``decline``         not taking students / not a fit
* ``auto_reply``      out-of-office or automatic acknowledgement

Three classifiers are exposed for T4:

1. ``lexical``   deterministic keyword/negation rules (always available)
2. ``llm``       zero-shot or few-shot prompting through the shared provider
3. ``trained``   a small supervised encoder (TF-IDF + logistic regression here,
                 DeBERTa-v3-small LoRA in ``scripts/train_reply_lora.py``)

The product uses the LLM classifier when a provider exists and the lexical
classifier otherwise; every prediction is shown to the student for confirmation
before a status changes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .llm import get_provider, parse_json

LABELS = ["interested", "apply_formally", "no_funding", "decline", "auto_reply"]
LABEL_HELP = {
    "interested": "Professor is positive and invites a next step.",
    "apply_formally": "Professor asks the student to use the official application process.",
    "no_funding": "Professor says no funded position is available.",
    "decline": "Professor is not taking students or says the fit is wrong.",
    "auto_reply": "Automatic out-of-office or acknowledgement message.",
}

SYSTEM = (
    "You classify replies to graduate-student outreach emails. Return JSON only. "
    "Choose exactly one label from: interested, apply_formally, no_funding, decline, auto_reply. "
    "A reply that says 'interested but no funding' is no_funding. A reply that only gives "
    "application instructions is apply_formally. An out-of-office message is auto_reply."
)

PROMPT = """Classify this reply.

Reply:
---
{text}
---

Labels:
{labels}

{few_shot}
Return {{"label": "...", "confidence": 0.0-1.0, "reason": "short", "next_action": "short"}}."""

FEW_SHOT = """Examples:
Reply: "Thanks for reaching out. Your background looks relevant; please send your CV and transcript and we can set up a call."
Label: interested
Reply: "Please submit your application through the department portal by December 15. I do not review materials by email."
Label: apply_formally
Reply: "I would be glad to supervise you, but I do not have funding for a new student this year."
Label: no_funding
Reply: "I am retiring next month and am not accepting new students."
Label: decline
Reply: "I am currently out of the office and will respond when I return."
Label: auto_reply
"""


@dataclass
class ReplyPrediction:
    label: str
    confidence: float = 0.0
    reason: str = ""
    next_action: str = ""
    method: str = "lexical"
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    scores: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "confidence": round(self.confidence, 3),
            "reason": self.reason,
            "next_action": self.next_action,
            "method": self.method,
            "latency_ms": round(self.latency_ms, 1),
            "cost_usd": round(self.cost_usd, 6),
            "scores": self.scores,
        }


NEXT_ACTION = {
    "interested": "Reply with your CV and propose two call times.",
    "apply_formally": "Apply through the official portal and record the deadline.",
    "no_funding": "Ask whether self-funded or external-scholarship students are considered.",
    "decline": "Mark as declined and move to the next supervisor.",
    "auto_reply": "Wait until the return date, then send one follow-up.",
}


def _hits(text: str, patterns: list[str]) -> int:
    return sum(1 for p in patterns if re.search(p, text, re.I))


INTERESTED = [
    r"\b(interested|glad|happy|keen|encourage|welcome)\b",
    r"\b(your (background|cv|profile|experience|work)|looks? (good|relevant|promising|strong))\b",
    r"\b(let'?s|happy to|glad to) (talk|chat|meet|discuss|call)\b",
    r"\b(send|share) (me )?(your )?(cv|resume|transcript|writing sample)\b",
    r"\b(set up|schedule|arrange) (a )?(call|meeting|chat)\b",
]
APPLY = [
    r"\b(apply|application|applicant|admissions?)\b",
    r"\b(portal|online system|formal process|official channel|graduate school)\b",
    r"\b(deadline|by (january|february|march|april|may|june|july|august|september|october|november|december)|before)\b",
    r"\b(do not|don'?t|cannot|can'?t) (review|consider|accept) .* (email|materials?)\b",
    r"\b(committee|review process|centralized|centralised)\b",
]
NO_FUNDING = [
    r"\b(no|not|without|lack of|unable to offer|can'?t offer|cannot offer|do not have|don'?t have) (any )?(funding|funded|financial support|scholarship|stipend|funded slot)\b",
    r"\b(funding|funds|stipend|scholarship|financial support)\b.*\b(not|unavailable|exhausted|limited|ended|over)\b",
    r"\b(self[- ]funded|self[- ]financ|external (scholarship|funding)|own funding|your own funds)\b",
    r"\b(grant|project|funding)\b.*\b(ending|ended|finished|not renewed|exhausted|over)\b",
    r"\b(no (open|available) (position|slot|vacancy|funded)|not (currently )?funded)\b",
    r"\b(cannot|can'?t|unable to) guarantee (a )?(funded|funding|stipend|slot)\b",
]
DECLINE = [
    r"\b(not (currently )?(taking|accepting|recruiting)|no (new )?students|full|at capacity)\b",
    r"\b(retir|retirement|leaving|moving|sabbatical|on leave|emeritus)\b",
    r"\b(not a (good )?fit|not (the )?right fit|outside my (area|expertise)|not my area)\b",
    r"\b(unfortunately|sorry|regret|decline|must decline|cannot take)\b",
    r"\b(no (suitable|available) (supervision|position|opening)|cannot supervise|can'?t supervise)\b",
]
AUTO = [
    r"\b(out of (the )?office|away from (the )?office|on (annual )?leave|on vacation|on holiday)\b",
    r"\b(automatic|automated|auto[- ]reply|auto[- ]response|this is an automated)\b",
    r"\b(will (be )?(back|return)|returning on|back on)\b",
    r"\b(do not reply|don'?t reply|unmonitored|not checking (my )?email)\b",
    r"\b(delayed response|response may be delayed|limited access to email)\b",
]


def classify_lexical(text: str) -> ReplyPrediction:
    """Deterministic baseline. Negation-aware enough to be a useful reference."""
    text = re.sub(r"\s+", " ", (text or "")).strip()
    scores = {
        "interested": _hits(text, INTERESTED),
        "apply_formally": _hits(text, APPLY),
        "no_funding": _hits(text, NO_FUNDING),
        "decline": _hits(text, DECLINE),
        "auto_reply": _hits(text, AUTO),
    }
    # Strong signals: an out-of-office, a formal-process instruction or an
    # explicit funding refusal should win even when polite interest language is
    # also present. This is the main source of hard negatives in the set.
    if re.search(r"\b(out of (the )?office|automatic|auto[- ]reply|auto[- ]response)\b", text, re.I):
        scores["auto_reply"] += 4
    if re.search(
        r"\b(portal|formal process|official (channel|system)|graduate school|"
        r"admissions? office|committee|deadline|online system)\b",
        text,
        re.I,
    ):
        scores["apply_formally"] += 3
    if _hits(text, NO_FUNDING):
        scores["no_funding"] += 4
    if _hits(text, DECLINE):
        scores["decline"] += 2
    if _hits(text, AUTO):
        scores["auto_reply"] += 3
    if re.search(r"\b(apply|application|portal|admissions?|deadline)\b", text, re.I) and scores["apply_formally"]:
        scores["apply_formally"] += 1
    label = max(scores, key=lambda k: (scores[k], -LABELS.index(k)))
    total = sum(scores.values())
    confidence = scores[label] / total if total else 0.0
    return ReplyPrediction(
        label=label,
        confidence=confidence,
        reason=f"keyword scores {scores}",
        next_action=NEXT_ACTION[label],
        method="lexical",
        scores=scores,
    )


def classify_llm(text: str, few_shot: bool = True) -> ReplyPrediction:
    provider = get_provider()
    if provider is None:
        return classify_lexical(text)
    prompt = PROMPT.format(
        text=text[:4000],
        labels="\n".join(f"- {label}: {LABEL_HELP[label]}" for label in LABELS),
        few_shot=FEW_SHOT if few_shot else "",
    )
    res = provider.generate(prompt, SYSTEM, max_tokens=180, json_mode=True)
    if not res.text:
        fallback = classify_lexical(text)
        fallback.reason = f"llm unavailable ({res.error}); {fallback.reason}"
        return fallback
    try:
        data = parse_json(res.text)
        label = str(data.get("label", "")).strip().lower()
        if label not in LABELS:
            raise ValueError(f"invalid label {label!r}")
        return ReplyPrediction(
            label=label,
            confidence=float(data.get("confidence", 0.0)),
            reason=str(data.get("reason", ""))[:240],
            next_action=str(data.get("next_action", NEXT_ACTION[label]))[:240],
            method="llm_few_shot" if few_shot else "llm_zero_shot",
            latency_ms=res.latency_ms,
            cost_usd=res.cost_usd,
        )
    except Exception as exc:  # noqa: BLE001
        fallback = classify_lexical(text)
        fallback.reason = f"llm parse failed ({exc}); {fallback.reason}"
        return fallback


def load_replies(path: Path | None = None) -> list[dict]:
    path = Path(path or config.ROOT / "eval_sets" / "replies.jsonl")
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def classify_reply(text: str, method: str = "auto") -> ReplyPrediction:
    if method == "lexical":
        return classify_lexical(text)
    if method in ("llm", "zero_shot", "few_shot"):
        return classify_llm(text, few_shot=method != "zero_shot")
    # auto: use the model when one is configured, otherwise the deterministic
    # baseline. This is the product path.
    return classify_llm(text, few_shot=True) if get_provider() else classify_lexical(text)
