"""Tests for F3 retrieval, BM25, RRF fusion, reranker score preservation & inactive flagging."""

from __future__ import annotations

import numpy as np

from prospect.corpus import Corpus, Paper, Professor
from prospect.pipeline import _minmax
from prospect.retrieval import ProfessorIndex, rank_papers
from prospect.text import BM25


def _synthetic_corpus() -> Corpus:
    corpus = Corpus.__new__(Corpus)
    corpus.dir = None
    corpus.institutions = [
        {"id": "I1", "name": "Test University", "country": "CA"},
    ]
    corpus.professors = {
        "P1": Professor(
            id="P1",
            openalex_id="A1",
            name="Dr. NLP Active",
            institution_id="I1",
            institution="Test University",
            country="CA",
            works_count=80,
            last_pub_year=2025,
            topics=[{"id": "T1", "name": "Natural Language Processing"}, {"id": "T2", "name": "Retrieval-Augmented Generation"}],
        ),
        "P2": Professor(
            id="P2",
            openalex_id="A2",
            name="Dr. Vision Active",
            institution_id="I1",
            institution="Test University",
            country="CA",
            works_count=120,
            last_pub_year=2025,
            topics=[{"id": "T3", "name": "Computer Vision"}, {"id": "T4", "name": "3D Reconstruction"}],
        ),
        "P3": Professor(
            id="P3",
            openalex_id="A3",
            name="Dr. NLP Inactive",
            institution_id="I1",
            institution="Test University",
            country="CA",
            works_count=40,
            last_pub_year=2020,
            topics=[{"id": "T1", "name": "Natural Language Processing"}],
        ),
    }
    corpus.papers_by_professor = {
        "P1": [
            Paper(
                id="W1000001",
                professor_id="P1",
                title="Hybrid Retrieval and Claim Verification for Scientific QA",
                abstract="We combine BM25 and dense embeddings with cross-encoder reranking for grounded QA.",
                year=2025,
            )
        ],
        "P2": [
            Paper(
                id="W1000002",
                professor_id="P2",
                title="Neural Radiance Fields for Autonomous Robotics",
                abstract="Real-time 3D scene reconstruction from monocular RGB cameras.",
                year=2025,
            )
        ],
        "P3": [
            Paper(
                id="W1000003",
                professor_id="P3",
                title="Early Statistical Machine Translation",
                abstract="Phrase-based alignment models for bilingual corpora.",
                year=2020,
            )
        ],
    }
    corpus.papers = {p.id: p for ps in corpus.papers_by_professor.values() for p in ps}
    corpus.seeds = []
    corpus._docs = {}
    return corpus


def test_bm25_ranks_matching_professor_first():
    corpus = _synthetic_corpus()
    idx = ProfessorIndex(corpus, ["P1", "P2", "P3"])
    ranked = idx.rank("hybrid retrieval BM25 dense embeddings grounded QA", method="bm25", k=3)
    assert ranked[0][0] == "P1"
    assert ranked[0][1] > ranked[1][1]


def test_rrf_combines_two_rankings():
    corpus = _synthetic_corpus()
    idx = ProfessorIndex(corpus, ["P1", "P2", "P3"])
    fused = idx._rrf([0, 1, 2], [0, 2, 1])
    assert fused[0] > fused[1]
    assert np.isclose(fused[1], fused[2])


def test_hybrid_rerank_preserves_distinct_scores(monkeypatch):
    """Regression test: hybrid_rerank must return real reranker scores (not all 0.0)."""
    corpus = _synthetic_corpus()
    idx = ProfessorIndex(corpus, ["P1", "P2", "P3"])

    class DummyEmbedder:
        def encode_cached(self, texts, ns):
            return np.eye(len(texts), dtype=np.float32)

        def encode(self, texts):
            return np.array([[1.0, 0.0, 0.0]], dtype=np.float32)

    class DummyReranker:
        def score(self, query, docs):
            return [4.2, -1.5, 0.3][: len(docs)]

    monkeypatch.setattr("prospect.retrieval.Embedder.get", lambda: DummyEmbedder())
    monkeypatch.setattr("prospect.retrieval.Reranker.get", lambda: DummyReranker())

    ranked = idx.rank("retrieval QA", method="hybrid_rerank", k=3)
    scores = [s for _, s in ranked]
    assert scores[0] > scores[1] > scores[2]
    # Minmax normalization must not collapse all fits to 1.0
    fits = _minmax(scores)
    assert fits[0] == 1.0 and fits[-1] == 0.0


def test_professor_inactive_flag():
    corpus = _synthetic_corpus()
    assert corpus.professors["P1"].is_inactive(reference_year=2026) is False
    assert corpus.professors["P3"].is_inactive(reference_year=2026) is True


def test_rank_papers_bm25():
    corpus = _synthetic_corpus()
    papers = list(corpus.papers.values())
    ranked = rank_papers("3D scene reconstruction robotics", papers, method="bm25", k=2)
    assert ranked[0][0].id == "W1000002"
