# PROSPECT: Evidence-Grounded Supervisor Discovery and Outreach

**System demonstration paper** · Pure Product track · AI-4009 Generative AI

Mishal Fatima (23i-0776), Abdullah Amin (23i-0691) · Supervisor: Dr. Akhtar Jamil

---

## Abstract

Finding a research supervisor is a matching problem followed by a trust problem.
Students must locate professors whose recent work fits their interests, verify
that the fit is real rather than topical, and then write an email that is
specific without overclaiming. PROSPECT is a web product that supports the whole
path: it turns a CV into a structured research profile, discovers and ranks
supervisors over an open bibliographic corpus, explains each match with cited
papers, drafts an outreach email whose claims about the professor are checked
against the cited abstracts, and tracks the resulting Gmail draft, reply and
10-day follow-up. The product never sends email; the student approves every
draft. We describe the system, its guardrails, and an evaluation of its
retrieval, drafting, explanation and reply-classification components. On a frozen
pilot corpus, hybrid retrieval reaches nDCG@10 = 0.941 with 230 ms latency,
the verified extractive drafter produces zero unsupported claims on 60
examples, and a lexical reply classifier reaches 0.973 accuracy on 150 held-out
replies. We also report where the approach does not yet work: a 7B local model
on a T4 produced mostly unsupported claims, and a LoRA reply classifier trained
on only 50 examples underfits badly. These negative results motivate the
product's design choice to keep deterministic guardrails around every model.

## 1. Introduction

A graduate applicant looking for a supervisor typically has to search faculty
pages, read recent papers, guess whether a professor is taking students, and
write a personalized email. Each step is a different kind of task: retrieval,
evidence synthesis, constrained generation and correspondence tracking. Existing
tools cover fragments. Search engines rank pages, not people; email assistants
help with prose, not with whether a claim about a professor is true.

PROSPECT is a Pure Product: a complete workflow with AI where AI adds value and
deterministic code where correctness matters. The product is built around three
claims:

1. **A match should be explainable.** Every explanation sentence about a
   professor cites a paper that was actually supplied to the model.
2. **A draft should be checkable.** Claims are extracted from the email and
   verified against the cited abstract; unsupported claims are surfaced, not
   silently rewritten.
3. **The human keeps the decision.** The system creates a Gmail draft, never a
   sent message, and a reply classification is a suggestion until confirmed.

The demonstration runs in the browser (Next.js) or as a static demo served by the
FastAPI application. The rest of this paper describes the system, the
evaluation, and the lessons from building it.

## 2. System overview

### 2.1 Workflow

| Feature | What the user does | What the system does |
| --- | --- | --- |
| F1 Profile | Uploads a PDF CV | Extracts text, parses sections, optionally normalises with an LLM, validates with Pydantic; the user edits every field |
| F2 Targets | Chooses countries/institutions, degree, intake, topics | Narrows the candidate pool |
| F3 Discovery | Presses “Build my shortlist” | Agent-style corpus queries, BM25 + dense retrieval + RRF, optional rerank, score = 0.75 fit + 0.15 recency + 0.10 activity |
| F4 Evidence | Opens a match | Retrieves the professor's papers, writes a cited explanation, verifies every professor-work sentence |
| F5 Draft | Chooses a condition and presses “Draft email” | RAG prompt, claim extraction, verification, at most one regeneration |
| F6 Gmail | Reviews and approves | Creates a Gmail draft (or a local outbox payload); never sends |
| F7 Replies | Marks sent, presses “Sync tracked replies” | Reads only tracked threads, classifies the reply, creates a 10-day Calendar reminder |
| F8 Dashboard | Confirms or edits | Shows drafts, status, sent/follow-up dates, suggested reply, next action; export/delete |

### 2.2 Guardrails

The model writes prose; deterministic code owns the contract. Length limits,
banned phrases, citation extraction, claim support decisions, regeneration and
scheduling are all code. The Gmail scopes are `gmail.compose` and
`gmail.readonly`; a CI check fails if a send endpoint or send scope appears. Claim
citations are filtered against the retrieved evidence before verification, so a
model cannot cite a paper it was not given.

### 2.3 Provider abstraction

One `generate()` contract supports Gemini, OpenAI-compatible endpoints,
Anthropic, Ollama and local Hugging Face transformers (4-bit on GPU). This let us
run the same harness on a laptop, a Colab T4 and hosted APIs, and it keeps the
product usable offline with deterministic fallbacks.

## 3. Evaluation

Full numbers, per-task examples and error analysis are in
[`docs/evaluation.md`](evaluation.md) and `results/`. We summarise the main
findings.

**T1 retrieval.** With silver labels (same institution plus an exact OpenAlex
topic overlap), BM25 reaches nDCG@10 = 0.938 locally. On Colab with dense
retrieval, hybrid reaches 0.941 at 230 ms; adding a cross-encoder reranker
*lowered* nDCG@10 to 0.923 and raised latency to 3.7 s, so the reranker is not
used by default.

**T2 grounded drafting / F4 explanations.** On 60 examples, the verified
extractive drafter produced 2 claims per email, zero unsupported claims, zero
banned phrases and zero over-length emails. F4 reached verified rate 1.0,
citation correctness 1.0 and groundedness 1.0 with a p95 of 3.5 ms. These are
deterministic rows; they demonstrate the guardrail, not the prose quality of a
large model. Human personalization ratings are left to two raters.

**T3 model comparison.** In a 10-example slice on a Colab Tesla T4,
Qwen2.5-7B-Instruct (4-bit) took 29.3 s per verified draft and produced an
unsupported-claim rate of 0.95 with verified rate 0; the deterministic writer
took 3.2 ms with zero unsupported claims. The 7B model writes fluent emails but
frequently attributes the wrong finding to the wrong paper. This is exactly the
failure the verifier is designed to expose.

**T4 reply classification.** On 150 held-out replies (30/class), the lexical
baseline reaches accuracy 0.973 and macro-F1 0.973; TF-IDF + logistic regression
reaches 0.960/0.959. A LoRA DeBERTa-v3-small trained on the 50-example dev split
underfits (see `results/t4_lora_summary.json`), which is unsurprising at this data
scale and is reported rather than hidden.

**Latency and cost.** Local deterministic components are milliseconds and cost
nothing. The T3 local run is GPU-bound; hosted model prices are in
`src/prospect/config.py` and are only charged when a provider reports token
usage. The trace summary in the UI shows p50/p95 and cost for every LLM event.

## 4. Related work

PROSPECT builds on retrieval-augmented generation, reciprocal-rank fusion,
claim verification, and reply-intent classification. It differs from a generic
RAG chatbot in that the output is a multi-step product workflow with external
actions (Gmail drafts, Calendar events) and explicit human confirmation points.
The evaluation follows the assignment's controlled-comparison requirement:
each AI choice is compared against an alternative on a fixed dataset.

## 4.1 Demonstration scenario

The live demonstration should use a realistic CV and a fixed target:

1. Upload a PDF CV for a student interested in privacy-preserving machine learning.
2. Confirm the extracted profile and select Canada plus the pilot institution.
3. Build a shortlist and open a professor with at least two recent papers.
4. Inspect the cited fit explanation and one unsupported or malformed model output.
5. Generate a verified draft and approve the local outbox draft.
6. Mark the draft sent and confirm a simulated reply plus the 10-day follow-up.

The failure scenarios are: a CV containing instruction text, an unavailable
hosted model, an empty or malformed retrieval result, and an ambiguous reply.
All should produce visible fallback or human-review behavior rather than an
automatic send.

The corresponding workflow and system architecture figures, as well as
retrieval and reply-classification comparison charts, are included in the IEEE
paper and can be regenerated with `python scripts/build_paper_figures.py`.

## 4.3 Implementation and data model

The implementation uses a Next.js frontend, a FastAPI service, and SQLite.
The web application provides profile editing, target selection, shortlist
cards, evidence views, claim-highlighted drafts, reply confirmation and
export/delete controls. The API owns deterministic parsing, ranking,
verification, database operations and external integrations.

SQLite stores users, CV-derived profiles, targets, shortlist snapshots,
explanations, drafts, outreach status, events and follow-up dates. The
scholarly corpus is stored as reproducible JSONL files containing professor,
paper and seed metadata. A zero-build static interface is also served by
FastAPI for offline demonstrations and environments without Node.js.

## 4.4 Engineering and observability

The repository includes Dockerfiles for both services and a Docker Compose
configuration that starts the complete product. GitHub Actions runs Python
tests, the no-send guard, Next.js typechecking and building, and Docker builds.
Environment variables configure model providers, OAuth credentials, database
locations and allowed browser origins.

Every provider call passes through a common abstraction that records the
provider, model, token counts, latency, cost, success state and error text.
The system appends traces to JSONL locally and can export events to Langfuse.
Prompt and completion content is disabled by default to protect student data.

## 4.5 Safety and fallback behavior

Prompt-injection text embedded in a CV is removed before the text reaches a
hosted parser. Invalid PDF types and uploads above 12 MB are rejected by the
API. Provider exceptions and empty completions return deterministic fallbacks
instead of failing the workflow. The claim verifier checks citations against
retrieved paper IDs and blocks unsupported professor-work sentences.

Gmail integration requests compose and tracked-read scopes, not a send scope.
The product creates drafts and student actions remain approval-gated.
Calendar integration creates only a follow-up event after the student records
that outreach was sent. The CI no-send guard scans product code for send
endpoints and send scopes.

## 4.2 Safety evaluation

The repository includes a focused adversarial safety dataset for prompt
injection, noisy text, malformed text and invalid API operations. The lexical
CV guard removes instruction-like lines before hosted generation. API tests
cover wrong file types, files over 12 MB, invalid draft modes and the Gmail
offline mode. The zero-send CI check prohibits Gmail send endpoints and send
scopes.

## 5. Limitations and lessons

- **Data scale.** The pilot corpus has 21 professors and 66 papers; the label
  set is a silver proxy, not human relevance judgments. A larger OpenAlex pull
  and human labels are the next step.
- **Verifier recall.** Lexical support can miss a correct paraphrase and can
  accept a claim that shares vocabulary but reverses a relation. An LLM judge
  improves recall but adds cost and its own errors; the product exposes the
  uncertainty rather than hiding it.
- **Local models.** A 7B model on a T4 is too slow for interactive use and, in
  our slice, too unreliable without stronger verification. The product defaults
  to a hosted model when configured and to the extractive writer otherwise.
- **Human evaluation.** SUS and two-rater quality ratings require people; the
  protocols and sheets are in the repository, and the results are left for the
  team to run.

## 6. Conclusion

PROSPECT demonstrates that a supervisor-discovery product can be built around
evidence and user control rather than around a chat box. The system is complete
end to end: CV to profile, discovery to cited explanation, draft to checked
Gmail draft, reply to classified status and reminder. Its evaluation is
deliberately mixed: strong deterministic guardrails, competitive retrieval, and
honest negative results for small local models and low-data fine-tuning. The
next iteration should scale the corpus, add human labels and usability data, and
strengthen the verifier with a calibrated judge ensemble.

## References

1. Lewis et al. *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.* NeurIPS 2020.
2. Cormack et al. *Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods.* SIGIR 2009.
3. Thakur et al. *BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information Retrieval Models.* NeurIPS 2021.
4. Reimers & Gurevych. *Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks.* EMNLP 2019.
5. He et al. *DeBERTa: Decoding-enhanced BERT with Disentangled Attention.* ICLR 2021.
6. Hu et al. *LoRA: Low-Rank Adaptation of Large Language Models.* ICLR 2022.
7. OpenAlex. *The OpenAlex dataset.* https://openalex.org (CC0).
