# PROSPECT documentation

PROSPECT is an evidence-grounded supervisor discovery and outreach product for
graduate applicants. It was built for AI-4009 Generative AI (FAST-NUCES) by
Mishal Fatima (23i-0776) and Abdullah Amin (23i-0691), supervised by Dr. Akhtar
Jamil.

This folder is the Assignment 4 documentation set:

| Document | Purpose |
| --- | --- |
| [architecture.md](architecture.md) | Components, data flow, design decisions and trade-offs |
| [evaluation.md](evaluation.md) | T1–T4, F4, latency/cost, error analysis and limitations |
| [model-card.md](model-card.md) | Models used, intended use, risks and mitigations |
| [privacy.md](privacy.md) | Data handling, OAuth scopes, retention, export and deletion |
| [deployment.md](deployment.md) | Local, Docker, Vercel and Google Cloud setup |
| [demo-paper.md](demo-paper.md) | System demonstration paper (Pure Product track) |
| [PROSPECT-System-Demonstration-Paper.pdf](PROSPECT-System-Demonstration-Paper.pdf) | IEEE-style 4-page system demonstration paper (PDF) |
| [PROSPECT-System-Demonstration-Paper.tex](PROSPECT-System-Demonstration-Paper.tex) | IEEEtran editable LaTeX source |
| [figures/](figures/) | Workflow, architecture, and evaluation figures used in the paper |
| [pitch.md](pitch.md) | Investor pitch outline |
| [usability-study.md](usability-study.md) | SUS protocol and analysis template |
| [rating-protocol.md](rating-protocol.md) | Two-rater protocol for T2/F4 quality ratings |
| [ai-tool-declaration.md](ai-tool-declaration.md) | AI tool use declaration |
| [product-requirements.md](product-requirements.md) | Pure Product requirements and acceptance criteria |
| [user-guide.md](user-guide.md) | End-user workflow and deployment runbook |
| [safety-evaluation.md](safety-evaluation.md) | Prompt-injection and robustness evidence |
| [product-evaluation-report.md](product-evaluation-report.md) | Pure Product functional, AI and performance evaluation report |
| [api-documentation.md](api-documentation.md) | Route, validation and OpenAPI documentation |

The repository root [README.md](../README.md) is the quick-start guide.

Regenerate the paper's vector figures with
`python scripts/build_paper_figures.py` after installing the `paper` extra.
