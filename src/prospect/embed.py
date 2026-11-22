"""Dense embeddings (BGE-small) with a deterministic on-disk cache.

The embedding model is small enough to run on CPU, so the application and the
evaluation harness always use the same encoder. GPU is used when available.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import config


class Embedder:
    _instance: "Embedder | None" = None

    def __init__(self, model_name: str = config.EMBED_MODEL):
        from sentence_transformers import SentenceTransformer

        try:
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:  # noqa: BLE001
            device = "cpu"
        self.model_name = model_name
        self.device = device
        self.model = SentenceTransformer(model_name, device=device)
        self.dim = self.model.get_sentence_embedding_dimension()

    @classmethod
    def get(cls) -> "Embedder":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        vecs = self.model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return np.asarray(vecs, dtype=np.float32)

    def encode_cached(self, texts: list[str], namespace: str) -> np.ndarray:
        """Cache embeddings keyed by model + exact text list."""
        digest = hashlib.sha256(
            (self.model_name + "\n" + "\n".join(texts)).encode("utf-8")
        ).hexdigest()[:16]
        cache = config.DATA / "cache" / f"{namespace}_{digest}.npy"
        cache.parent.mkdir(parents=True, exist_ok=True)
        if cache.exists():
            arr = np.load(cache)
            if arr.shape[0] == len(texts):
                return arr
        arr = self.encode(texts)
        np.save(cache, arr)
        return arr


def cosine_matrix(query: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """Rows are already L2-normalised, so a dot product is cosine similarity."""
    return matrix @ query


def top_k(scores: np.ndarray, k: int) -> list[int]:
    if len(scores) == 0:
        return []
    k = min(k, len(scores))
    idx = np.argpartition(-scores, k - 1)[:k]
    return list(idx[np.argsort(-scores[idx])])


def save_meta(path: Path, meta: dict) -> None:
    path.write_text(json.dumps(meta, indent=2))
