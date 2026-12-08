# Investor pitch outline

**PROSPECT** · Find the people behind the papers.

## 1. The problem

Applying to a graduate supervisor is a high-stakes, low-information workflow:

- Faculty pages are stale and inconsistent; students must read papers to know
  what a professor actually works on.
- Generic email assistants help write, but not with *whether the claim is true*.
- Outreach is fragmented across spreadsheets, inboxes and calendar reminders.
- Students from smaller universities have less access to the informal network
  that tells them who is recruiting.

The current alternative is manual search plus a generic LLM, which produces
confident, uncited, sometimes wrong emails.

## 2. The product

PROSPECT turns a CV into:

1. A ranked shortlist of supervisors, with the papers behind every match.
2. A verified outreach draft: every claim about the professor is checked against
   the cited abstract.
3. A Gmail draft (never sent) and a tracked reply + 10-day follow-up.

**Why now.** OpenAlex made research metadata open and free; small, cheap
embedding models make local retrieval practical; and students already expect AI
assistance but not AI recklessness.

## 3. Demo (3 minutes)

1. Upload a CV → editable profile.
2. Choose “Canada, privacy” → shortlist with score breakdown.
3. Open evidence → cited explanation.
4. Draft → claim preview with supported/unsupported highlights.
5. Approve → local outbox/Gmail draft, tracker, reminder.

## 4. Market

- Primary: MS/PhD applicants in CS and adjacent fields (millions globally),
  starting with international applicants to Canadian, US, UK, EU and Australian
  programs.
- Adjacent: university career centers, scholarship programs, mentoring NGOs.
- Bottom-up: students pay per season; institutions license for cohorts.

## 5. Business model

| Tier | Price | What |
| --- | --- | --- |
| Free | $0 | 5 drafts/season, local demo, no Gmail |
| Student Pro | $8–12/month or $29/season | Unlimited shortlist, Gmail drafts, tracker, reminders |
| University / cohort | per-seat license | Admin dashboard, privacy controls, cohort analytics |
| API | usage-based | Verified outreach generation for partners |

Cost drivers: hosted model tokens (cents per email) and storage. Local models
can run for privacy-sensitive deployments.

## 6. Moat

- The **verification loop** and the evidence/citation contract, not the prompt.
- A product workflow with real integrations (Gmail drafts, Calendar) and a
  privacy story: no send scope, tracked threads only, export/delete.
- Evaluation discipline: every AI choice has a baseline and a measured result.

## 7. Evidence so far

- End-to-end product: F1–F8 implemented; web app builds and runs.
- Retrieval: hybrid nDCG@10 0.941 on the pilot; reranker rejected on latency.
- Drafting: zero unsupported claims on 60 deterministic examples; the verifier
  catches a 7B local model's errors.
- Reply classification: 0.973 accuracy with the lexical baseline on 150
  held-out replies.
- Open-source reproducibility: frozen corpus, evaluation harness, model cards.

## 8. Roadmap

- **Now:** pilot corpus, human usability study (8 participants), two-rater
  quality ratings, production deployment.
- **Next 6 months:** full OpenAlex corpus, calibration of the verifier, reply
  classifier trained on real (consented) replies, university pilot.
- **12 months:** cohort product, API, multilingual CVs and emails.

## 9. The ask

- Pre-seed to fund: one full-time engineer, one ML engineer, compute for
  evaluation, and a 200-student pilot.
- Use of funds: 45% engineering, 25% ML/evaluation, 20% go-to-market, 10%
  operations.

## 10. Team

Mishal Fatima and Abdullah Amin, CS undergraduates at FAST-NUCES, supervised by
Dr. Akhtar Jamil. We built the product, the evaluation harness and the
documentation; the repository shows each component and its measured result.

**Contact:** `abdullahamin231@gmail.com` · Demo URL: **to be added after VPS deployment** · [GitHub](https://github.com/abdullahamin231/prospect-genai)

## Lean Canvas appendix

| Lean Canvas field | PROSPECT |
| --- | --- |
| Problem | Supervisor search is slow, fragmented and prone to unsupported claims |
| Customer segments | MS/PhD applicants, university career offices, international applicants |
| Unique value proposition | Evidence-grounded supervisor discovery with no automatic sending |
| Solution | CV profiling, hybrid retrieval, cited explanations, verified drafts, reply tracking |
| Channels | University career offices, student communities, scholarship programs |
| Revenue streams | Seasonal subscriptions, university licences, partner API usage |
| Cost structure | Engineering, model usage, hosting, evaluation, support |
| Key metrics | Shortlist completion, verified claim rate, draft approval, SUS, conversion |
| Unfair advantage | Verification contract, privacy controls and measured baselines |
