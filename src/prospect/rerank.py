"""Cross-encoder reranker (ms-marco-MiniLM-L-6-v2).

This is the "hybrid + cross-encoder reranker" alternative in T1. It is small
enough for CPU use in the demo; the proposal's bge-reranker-base can be swapped
in with PROSPECT_RERANK_MODEL.
"""

from __future__ import annotations

from . import config


def rerank_available() -> bool:
    """True when the optional cross-encoder dependency is installed."""
    try:
        import sentence_transformers  # noqa: F401

        return True
    except Exception:  # noqa: BLE001
        return False


class Reranker:
    _instance: "Reranker | None" = None

    def __init__(self, model_name: str = config.RERANK_MODEL):
        from sentence_transformers import CrossEncoder

        try:
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:  # noqa: BLE001
            device = "cpu"
        self.model_name = model_name
        self.device = device
        self.model = CrossEncoder(model_name, device=device, max_length=512)

    @classmethod
    def get(cls) -> "Reranker":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def score(self, query: str, docs: list[str], batch_size: int = 32) -> list[float]:
        if not docs:
            return []
        pairs = [[query, d] for d in docs]
        scores = self.model.predict(pairs, batch_size=batch_size, show_progress_bar=False)
        return [float(s) for s in scores]
