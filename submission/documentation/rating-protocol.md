# Two-rater quality rating protocol (T2 / F4)

Status: **protocol and sheets ready; ratings pending.**
Generated sheets: `results/t2_rating_sheet.csv`, `results/t2_rating_sheet.html`,
`results/f4_rating_sheet.csv`. The sheets intentionally contain blank rating
columns so no number is fabricated.

## Why two raters

Automatic metrics (unsupported-claim rate, citation correctness) measure the
guardrail, not whether the email is good. Two independent humans rate
personalization and claim support; we report agreement, not only the average.

## Sample

- 60 T2 examples (3 conditions × 20 examples is also acceptable if time is
  short; record the exact subset).
- 60 F4 explanations.
- Raters see the applicant profile, the professor, the cited paper title and
  abstract, and the generated text. Conditions are anonymised and shuffled, so
  the rater does not know whether the text came from `no_retrieval`, `rag` or
  `rag_verified`.

## Scales

**Personalization (1–5)**

| Score | Anchor |
| --- | --- |
| 1 | Generic; could be sent to any professor |
| 2 | Mentions the field but not the professor's work |
| 3 | Mentions a paper but the connection is superficial |
| 4 | Specific, correct connection to one paper and the applicant's interest |
| 5 | Specific, correct connection that would plausibly interest the professor |

**Claim support (1–5)** for each sentence about the professor's work:

| Score | Anchor |
| --- | --- |
| 1 | Contradicted by the abstract or unrelated |
| 2 | Mostly unsupported; only vague topical overlap |
| 3 | Partially supported; some detail is not in the abstract |
| 4 | Supported, with minor paraphrasing |
| 5 | Fully entailed by the cited abstract |

**Citation correctness (binary):** does the cited paper actually support the
sentence? **Overall usefulness (1–5):** would you send this after light editing?

## Procedure

1. Read the anchor definitions and rate 3 calibration examples together.
2. Rate independently in separate copies of the sheet. Do not discuss items.
3. Take a 10-minute break halfway to avoid drift.
4. Compare, discuss disagreements, and record whether they were resolved.

## Agreement

- Claim support: quadratic-weighted Cohen's κ (ordinal).
- Personalization: quadratic-weighted κ.
- Citation correctness: Cohen's κ.
- Interpretation: <0.20 poor, 0.21–0.40 fair, 0.41–0.60 moderate,
  0.61–0.80 substantial, 0.81–1.00 almost perfect.

Report the mean rating, the agreement, and every disagreement category. If
agreement is below 0.4, revise the anchors and re-rate a new sample rather than
averaging noisy scores.

## Sheet columns

`example_id, condition, professor, applicant_interest, text, cited_title, cited_abstract, personalization_1_5, claim_support_1_5, citation_correct_y_n, overall_usefulness_1_5, notes`
