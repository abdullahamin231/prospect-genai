"""Build the frozen T4 reply-classification set.

The set is synthetic but realistic: 40 paraphrases per class, anonymised (no
names, universities or addresses), with a 10-per-class development split for
few-shot prompts and a 30-per-class held-out test split. Keeping the generator
in the repository makes the label definition auditable; the JSONL file is the
frozen artefact used by every experiment.

Usage:
    python scripts/build_reply_dataset.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval_sets" / "replies.jsonl"

OPENERS = {
    "interested": [
        "Thanks for your note — I read it with interest.",
        "Your email stood out; the overlap with our work is real.",
        "I am glad you reached out.",
        "This is a timely message; your background looks relevant.",
        "I enjoyed reading about your project.",
        "Thanks for the detailed introduction.",
        "I would be happy to discuss this further.",
        "Your interests align well with what we are doing.",
    ],
    "apply_formally": [
        "Thanks for your interest.",
        "Thank you for reaching out.",
        "I appreciate your note.",
        "Thanks for your email.",
        "Good to hear from you.",
        "Thank you for contacting me.",
        "I received your message.",
        "Thanks for your interest in the group.",
    ],
    "no_funding": [
        "Thanks for your interest in the group.",
        "I appreciate your note.",
        "Thank you for reaching out.",
        "Your background is interesting.",
        "Thanks for your email.",
        "I am glad you wrote.",
        "Thanks for the detailed message.",
        "I read your note with interest.",
    ],
    "decline": [
        "Thank you for your note.",
        "Thanks for reaching out.",
        "I appreciate your interest.",
        "Thank you for writing.",
        "I read your email.",
        "Thanks for contacting me.",
        "I appreciate the detailed introduction.",
        "Thank you for considering my group.",
    ],
    "auto_reply": [
        "This is an automated response.",
        "Thank you for your email.",
        "I am currently out of the office.",
        "You have reached my inbox.",
        "Thanks for your message.",
        "This is an automatic reply.",
        "I am away from the office.",
        "Your email has been received.",
    ],
}

BODIES = {
    "interested": [
        "Please send your CV and transcript, and we can set up a short call next week.",
        "I encourage you to apply; I would be glad to talk after you send your materials.",
        "Could you share a writing sample and two references? Then let's schedule a chat.",
        "Your experience with the methods you describe would be useful in our group. Let's arrange a meeting.",
        "I think there is a good fit here. Send me your CV and we can discuss a possible project.",
    ],
    "apply_formally": [
        "Please apply through the department portal by December 15; I do not review materials by email.",
        "All applicants must use the official graduate admissions system. The deadline is January 10.",
        "Applications are handled centrally by the graduate school; please submit the formal application.",
        "I cannot consider email applications. Use the online portal and list me as a potential supervisor.",
        "The formal process is competitive. Submit through the university portal before the deadline.",
    ],
    "no_funding": [
        "I would be glad to supervise you, but I do not have funding for a new student this year.",
        "There is no funded position available in my group at the moment.",
        "My grant ends soon, so I cannot offer a stipend. I can only consider self-funded students.",
        "Unfortunately, funding for new students is exhausted; you would need an external scholarship.",
        "I have no open funded slot, though I am happy to discuss external funding options.",
    ],
    "decline": [
        "I am retiring next month and am not accepting new students.",
        "I am not taking on new students this year; my group is at capacity.",
        "Your work is interesting, but it is outside my area of expertise.",
        "Unfortunately, I cannot supervise new students at this time.",
        "I am moving institutions and will not be recruiting for the next cycle.",
    ],
    "auto_reply": [
        "I will be back on Monday and will respond to messages then.",
        "I am on leave until the end of the month and have limited access to email.",
        "I will return on January 6; please resend your message if it is urgent.",
        "This mailbox is not monitored while I am away. I will reply when I return.",
        "Response times may be delayed; I will get back to you after my return.",
    ],
}

CLOSERS = [
    "",
    "Best regards.",
    "Thanks.",
    "Sincerely.",
    "Looking forward to hearing from you.",
    "Please let me know if you need anything else.",
]

# A few deliberately hard, multi-intent messages. They are appended to the
# relevant class so the test set contains realistic negation and politeness.
HARD = {
    "interested": [
        "Your work on the methods you describe is close to ours. Send your CV and let's talk about a possible project.",
        "I would be glad to supervise you; let's set up a call after you send your transcript.",
    ],
    "apply_formally": [
        "I would be happy to consider you, but every applicant must apply through the portal first; I cannot review email applications.",
        "You seem like a good fit. Please submit the formal application by the deadline and list my name.",
    ],
    "no_funding": [
        "I am interested in your work and would like to supervise you, but there is no funding available for a new student.",
        "Your project is relevant to our group. Unfortunately my grant has ended, so I cannot offer a stipend.",
        "I am interested in your profile and would be glad to talk. Please note that I cannot offer funding, so you would need a scholarship.",
        "Your background looks strong. I encourage you to apply and to send me your CV, though I cannot guarantee a funded slot.",
    ],
    "decline": [
        "Thank you for your interest, but I am not accepting students and your topic is outside my area.",
        "I appreciate the note. I am retiring and cannot take on new supervision.",
    ],
    "auto_reply": [
        "Thank you for your message. I am out of the office with limited email access and will respond after I return.",
        "This is an automated reply: I am away until the end of the month and will read messages when I am back.",
    ],
}


def build() -> list[dict]:
    rng = random.Random(4009)
    rows: list[dict] = []
    for label in OPENERS:
        normal = [
            f"{opener} {body}" for opener in OPENERS[label] for body in BODIES[label]
        ]
        normal = [(m + " " + rng.choice(CLOSERS)).strip() for m in normal]
        rng.shuffle(normal)
        dev = normal[:10]
        hard = [f"{m} {rng.choice(CLOSERS)}".strip() for m in HARD[label]]
        test = normal[10 : 40 - len(hard)] + hard
        rng.shuffle(dev)
        rng.shuffle(test)
        for split, messages in (("dev", dev), ("test", test)):
            for text in messages:
                rows.append(
                    {
                        "id": f"R{len(rows)+1:03d}",
                        "text": text,
                        "label": label,
                        "split": split,
                        "source": "synthetic_paraphrase",
                        "difficulty": "hard" if any(h in text for h in HARD[label]) else "normal",
                    }
                )
    rng.shuffle(rows)
    for index, row in enumerate(rows, start=1):
        row["id"] = f"R{index:03d}"
    return rows


def main() -> None:
    rows = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    counts: dict[str, int] = {}
    splits: dict[str, int] = {}
    for row in rows:
        counts[row["label"]] = counts.get(row["label"], 0) + 1
        splits[row["split"]] = splits.get(row["split"], 0) + 1
    print(json.dumps({"path": str(OUT), "rows": len(rows), "labels": counts, "splits": splits}, indent=2))


if __name__ == "__main__":
    main()
