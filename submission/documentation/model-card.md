# Model card

This card covers the learned components in PROSPECT. Deterministic components
(parser, BM25, verifier thresholds, Calendar scheduling) are described in the
architecture document.

## 1. Generation model (configurable)

| Field | Value |
| --- | --- |
| Default | Gemini 2.5 Flash (`gemini-2.5-flash`) |
| Alternatives | GPT-4o-mini, OpenRouter-hosted Gemini 2.5 Flash, Qwen2.5-7B-Instruct (4-bit, local), Qwen2.5-0.5B-Instruct (CPU), Ollama models |
| Access | `llm.py` provider abstraction; every provider is optional |
| Used for | CV field normalisation, fit-explanation prose, email drafting, claim judging (optional), reply intent (optional) |
| Not used for | Length limits, banned phrases, citation extraction, support decisions, scheduling, status changes |
| Temperature | 0.2 |
| Max output | 512 tokens by default; 180–420 for task prompts |

**Intended use.** Graduate applicants discovering supervisors and preparing
outreach. **Not intended for** sending mail autonomously, making admissions
decisions, or evaluating people.

**Known limitations.** Generation can paraphrase a paper incorrectly, invent a
plausible-sounding result, or write generic praise. The verifier catches many
but not all unsupported claims; a human reviews every draft. Local 7B Qwen on a
T4 was slow (~29 s per verified draft) and produced many unsupported claims in
the 10-example T3 slice, which is why the product defaults to a hosted model
when one is configured and to the verified extractive writer otherwise.

## 2. Reply classifier

| Field | Value |
| --- | --- |
| Classes | `interested`, `apply_formally`, `no_funding`, `decline`, `auto_reply` |
| Baselines | Keyword/negation rules; TF-IDF + logistic regression |
| Learned alternative | LoRA adapter on `microsoft/deberta-v3-small` (r=8, alpha=16, query/value projections) |
| Training data | 50 development replies; 150 frozen test replies (30/class) |
| Test result | See [evaluation.md](evaluation.md); the lexical baseline is currently strongest |
| Intended use | Suggest a label and next action to the student |
| Human oversight | Required: a reply never changes outreach status without confirmation |

**Risks.** A wrong `interested`/`decline` label could change what the student
does next. The UI shows confidence, the matched scores (lexical) and an explicit
confirm button. The classifier never replies on the student's behalf.

## 3. Retrieval and ranking

Not a generative model, but model-based when the retrieval extra is installed:
`BAAI/bge-small-en-v1.5` embeddings and an optional
`cross-encoder/ms-marco-MiniLM-L-6-v2` reranker, fused with BM25. See T1 in
[evaluation.md](evaluation.md) for the measured alternative comparison.

## 4. Data and privacy

- The pilot corpus is public OpenAlex metadata (CC0).
- CVs and drafts are user data stored locally in SQLite and uploads; they are
  never used for training.
- Prompts containing CV text are sent to the configured model provider only.
- Users can export or delete all their data from the dashboard.
- See [privacy.md](privacy.md) for details and retention.

## 5. Evaluation and reporting

Evaluation code lives in `eval/`; results are in `results/`. The harness never
invents a metric: if a model is unavailable it records the row as skipped or
deterministic. Human-rated fields (personalisation, claim support) are left
blank for two raters, with the protocol in
[rating-protocol.md](rating-protocol.md).
