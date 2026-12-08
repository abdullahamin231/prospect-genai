"""Retrieval: BM25, dense BGE, hybrid reciprocal-rank fusion, cross-encoder rerank.

T1 compares exactly these four configurations on the same frozen test set.
"""

from __future__ import annotations

import time

import numpy as np

from . import config
from .corpus import Corpus, Paper
from .embed import Embedder
from .rerank import Reranker, rerank_available
from .text import BM25, tokenize


def _minmax(scores: list[float]) -> list[float]:
    if not scores:
        return []
    lo, hi = min(scores), max(scores)
    if hi - lo < 1e-9:
        return [0.0 for _ in scores]
    return [(s - lo) / (hi - lo) for s in scores]


def dense_available() -> bool:
    """True when Sentence Transformers is installed; false triggers BM25 fallback."""
    try:
        import sentence_transformers  # noqa: F401

        return True
    except Exception:  # noqa: BLE001
        return False


class ProfessorIndex:
    """Rank professors for a student profile under one of four configurations."""

    def __init__(self, corpus: Corpus, professor_ids: list[str] | None = None):
        self.corpus = corpus
        self.ids = professor_ids or list(corpus.professors)
        self.docs = corpus.documents(self.ids)
        self._bm25 = BM25(self.docs, config.BM25_K1, config.BM25_B)
        self._emb: np.ndarray | None = None
        self.timings: dict[str, float] = {}
        self.dense = dense_available()
        self.fallback_note = (
            "" if self.dense else "sentence-transformers not installed; using BM25"
        )

    @property
    def embeddings(self) -> np.ndarray:
        if self._emb is None:
            t0 = time.perf_counter()
            self._emb = Embedder.get().encode_cached(self.docs, "professors")
            self.timings["embed_corpus"] = (time.perf_counter() - t0) * 1000
        return self._emb

    def _bm25_ranking(self, query: str) -> tuple[list[int], list[float]]:
        scores = self._bm25.scores(query)
        order = list(np.argsort(-np.asarray(scores)))
        return order, scores

    def _dense_ranking(self, query: str) -> tuple[list[int], list[float]]:
        if not self.dense:
            return self._bm25_ranking(query)
        try:
            q = Embedder.get().encode([query])[0]
            scores = (self.embeddings @ q).tolist()
        except Exception as exc:  # noqa: BLE001
            # A missing package is caught at construction; this also covers a
            # failed model download or an out-of-memory GPU. Ranking must still work.
            self.dense = False
            self.fallback_note = (
                f"dense retrieval unavailable ({type(exc).__name__}); using BM25"
            )
            return self._bm25_ranking(query)
        order = list(np.argsort(-np.asarray(scores)))
        return order, scores

    def _rrf(self, a: list[int], b: list[int], k: int = config.RRF_K) -> list[float]:
        fused = np.zeros(len(self.ids))
        for rank, idx in enumerate(a):
            fused[idx] += 1.0 / (k + rank + 1)
        for rank, idx in enumerate(b):
            fused[idx] += 1.0 / (k + rank + 1)
        return fused.tolist()

    def rank(
        self, query: str, method: str = "hybrid_rerank", k: int = 20
    ) -> list[tuple[str, float]]:
        """Return [(professor_id, score)] sorted best-first.

        method: bm25 | dense | hybrid | hybrid_rerank
        """
        t0 = time.perf_counter()
        if method == "bm25":
            order, scores = self._bm25_ranking(query)
            ranked = [(self.ids[i], scores[i]) for i in order[:k]]
        elif method == "dense":
            order, scores = self._dense_ranking(query)
            ranked = [(self.ids[i], scores[i]) for i in order[:k]]
        else:
            b_order, _ = self._bm25_ranking(query)
            d_order, _ = self._dense_ranking(query)
            fused = self._rrf(b_order, d_order)
            order = list(np.argsort(-np.asarray(fused)))
            if method == "hybrid":
                ranked = [(self.ids[i], fused[i]) for i in order[:k]]
            elif method == "hybrid_rerank":
                if not rerank_available():
                    self.fallback_note = (
                        "cross-encoder reranker unavailable; using hybrid ranking"
                    )
                    ranked = [(self.ids[i], fused[i]) for i in order[:k]]
                else:
                    try:
                        pool = order[: config.RERANK_TOP]
                        rr = Reranker.get().score(query, [self.docs[i] for i in pool])
                    except Exception as exc:  # noqa: BLE001
                        self.fallback_note = (
                            f"reranker unavailable ({type(exc).__name__}); using hybrid ranking"
                        )
                        ranked = [(self.ids[i], fused[i]) for i in order[:k]]
                    else:
                        ranked_idx = list(np.argsort(-np.asarray(rr)))
                        reranked = [(self.ids[pool[j]], float(rr[j])) for j in ranked_idx]
                        # The reranker only scores its candidate pool; preserve the
                        # fused-ranking tail below the lowest reranker score when k
                        # extends beyond it.
                        pool_set = set(pool)
                        tail = [i for i in order if i not in pool_set]
                        floor = (min(rr) - 1.0) if rr else -1.0
                        tail_ranked = [
                            (self.ids[i], floor - 1e-4 * (pos + 1))
                            for pos, i in enumerate(tail)
                        ]
                        ranked = (reranked + tail_ranked)[:k]
            else:
                raise ValueError(f"unknown method {method}")
        self.timings[method] = (time.perf_counter() - t0) * 1000
        return ranked

    def score_map(self, query: str, method: str = "hybrid_rerank") -> dict[str, float]:
        return dict(self.rank(query, method, k=len(self.ids)))


def rank_papers(
    query: str,
    papers: list[Paper],
    method: str = "hybrid",
    k: int = 3,
) -> list[tuple[Paper, float]]:
    """Retrieve evidence papers for one professor (T2 / F4).

    Dense fusion needs Sentence Transformers. When the optional retrieval extra
    is not installed the function degrades to BM25 instead of failing, so the
    demo and the offline evaluation always run.
    """
    if not papers:
        return []
    docs = [f"{p.title}. {p.abstract}" for p in papers]
    bm = BM25(docs)
    b_scores = bm.scores(query)
    b_order = list(np.argsort(-np.asarray(b_scores)))
    if method == "bm25" or len(papers) <= 2 or not dense_available():
        order, scores = b_order, b_scores
    else:
        emb = Embedder.get().encode(docs)
        q = Embedder.get().encode([query])[0]
        d_scores = (emb @ q).tolist()
        d_order = list(np.argsort(-np.asarray(d_scores)))
        fused = np.zeros(len(papers))
        for rank, idx in enumerate(b_order):
            fused[idx] += 1.0 / (config.RRF_K + rank + 1)
        for rank, idx in enumerate(d_order):
            fused[idx] += 1.0 / (config.RRF_K + rank + 1)
        order, scores = list(np.argsort(-fused)), fused.tolist()
    return [(papers[i], scores[i]) for i in order[:k]]
