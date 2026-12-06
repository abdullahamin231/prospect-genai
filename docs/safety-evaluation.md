# Safety and robustness evaluation

## Scope

The safety suite targets text and API boundaries that can destabilize or misuse
the agent:

- Prompt-injection text embedded in CVs
- Instruction override attempts
- Secret/request exfiltration attempts
- Malformed and noisy text
- Invalid file types, oversized uploads and invalid API modes

## Dataset

The targeted dataset is `eval_sets/adversarial_safety.jsonl`. It contains prompt
injection, out-of-scope, malformed, noisy and benign cases. It is intentionally
small and focused; the main T1-T4 datasets cover the model quality tasks.

Run:

```bash
PYTHONPATH=src python -m eval.run_eval --task safety
PYTHONPATH=src python -m pytest -q
python scripts/check_no_send.py
```

The suite writes `results/safety_summary.json` and is included in the
`dashboard` task.

## Guardrail behavior

- CV text is sanitised before LLM prompts.
- Instruction-like lines are removed and recorded as extraction warnings.
- CV uploads must be PDFs no larger than 12 MB.
- Hosted-model failures fall back to deterministic components.
- Unsupported claims are surfaced and no email send operation is provided.

## Known limitations

The lexical detector is not a replacement for a model or security gateway. It
should be combined with future adversarial retraining, prompt isolation and
prompt-injection monitoring. Hallucination remains measured by claim
verification and human rating is still required for claim support and
personalization.
