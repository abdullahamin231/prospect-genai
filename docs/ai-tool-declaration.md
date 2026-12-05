# AI tool declaration

AI-4009 requires teams to declare which AI tools they used and for what. This
file records the tools used in PROSPECT and in this submission.

## Product AI (part of the system)

| Tool/model | Where | Purpose |
| --- | --- | --- |
| Gemini 2.5 Flash (configurable) | `llm.py` | Optional CV normalisation, explanation prose, email drafting, reply classification, claim judging |
| Qwen2.5-7B-Instruct (4-bit) | `llm.py` (`HFProvider`) | Local T3 model comparison on a Colab Tesla T4 |
| Qwen2.5-0.5B-Instruct | `llm.py` (`HFProvider`) | CPU smoke test |
| `BAAI/bge-small-en-v1.5` | `embed.py` | Dense retrieval (optional extra) |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | `rerank.py` | Optional reranking, evaluated and not used by default |
| `microsoft/deberta-v3-small` + LoRA | `scripts/train_reply_lora.py` | T4 supervised reply classifier |
| TF-IDF + logistic regression | `eval/run_eval.py` | T4 classical baseline |
| BM25, reciprocal-rank fusion, lexical verifier | `retrieval.py`, `verify.py` | Non-generative baselines and guardrails |

## Development AI (used to build the submission)

| Tool | Use |
| --- | --- |
| OpenCode coding agent (SubQ Savant 1.4 Free) | Code exploration, implementation, documentation drafting, test and evaluation harnesses |
| Gemini/Qwen models via the PROSPECT provider layer | Running the T2/T3/T4 experiments reported in `docs/evaluation.md` |
| Transformers/PEFT | LoRA training script |

## What the team owns

The team decided the problem, the feature set, the architecture, the evaluation
questions and the interpretation of every result. AI-generated code and prose
were reviewed, executed and corrected by the team; no AI tool was listed as a
group member, and every reported number comes from a run in this repository
(or is explicitly marked as a human task that is pending).

## Reproducibility

- Evaluation: `python -m eval.run_eval --task all`
- Reply dataset: `python scripts/build_reply_dataset.py`
- LoRA: `python scripts/train_reply_lora.py`
- Results: `results/` (summaries committed; large example/trace files are
  regenerated and git-ignored).
