# Assignment 4 Submission Package

**Project:** PROSPECT — Evidence-Grounded Supervisor Discovery and Outreach  
**Team:** Mishal Fatima (23i-0776), Abdullah Amin (23i-0691)  
**Track:** Pure Product  
**Course:** AI-4009 Generative AI, FAST-NUCES

## Contents

- `written-work/` — 4-page system demonstration paper and LaTeX source.
- `pitch/` — 10-slide investor pitch.
- `documentation/` — README, architecture, AI card, product requirements,
  API documentation, user guide, deployment runbook and privacy document.
- `evaluation/` — product evaluation report, datasets, result summaries,
  error analysis, human-rating protocols and safety results.
- `code/` — complete repository source archive.
- `rubric/` — final self-evaluation form and source.
- `submission-manifest.md` — file index and checklist.

## Public deployment

The public VPS deployment is intentionally not claimed in this package. After
deployment, add the deployed URL to the README, pitch, rubric form and live
demonstration notes.

## Reproducibility

```bash
PYTHONPATH=src python3 -m pytest -q
PYTHONPATH=src python3 -m eval.run_eval --task all --limit 60
python3 scripts/check_no_send.py
cd web && npm run typecheck && npm run build
docker compose up --build
```

