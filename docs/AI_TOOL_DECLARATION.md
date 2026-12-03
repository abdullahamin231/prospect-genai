# AI Tool Declaration

In accordance with AI-4009 Generative AI Assignment 3 & Assignment 4 guidelines, the following AI tools were used during the development of PROSPECT:

| Tool | Purpose | Scope & Human Verification |
|---|---|---|
| **Antigravity (Gemini-powered coding assistant)** | Boilerplate generation, refactoring, unit/API test authoring, evaluation script scaffolding, and documentation formatting | All generated code, SQL schemas, Dockerfiles, and evaluation outputs were reviewed, executed locally (`pytest`, `eval_t1.py`, `eval_cv.py`, `eval_t5.py`, `eval_agent_safety.py`), and verified by the team. |
| **Google Gemini 2.5 Flash API** *(runtime model)* | Optional runtime LLM for CV-to-profile JSON normalization, fit explanations, email drafting, and claim verification | Wrapped behind Pydantic schema validation, deterministic fallbacks, and human-in-the-loop approval before any Gmail draft creation. |
| **BAAI/bge-small-en-v1.5 & ms-marco-MiniLM-L-6-v2** *(open-source models)* | Dense semantic embeddings and cross-encoder reranking for professor fit ranking | Evaluated quantitatively on the 60-seed T1 benchmark against BM25. |
