"""Tests for FastAPI F1-F3 endpoints, SQLite repository, and R8 delete-my-data cascade."""

from __future__ import annotations

import io
import os
from pathlib import Path

from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

os.environ["PROSPECT_LLM"] = "none"

from prospect import api, config
from prospect.corpus import Corpus, Paper, Professor
from prospect.db import Repository
from prospect.pipeline import ProspectService


def _sample_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    y = 740
    for ln in [
        "Mishal Fatima",
        "mishal.fatima@nu.edu.pk",
        "Summary",
        "Final-year Computer Science student focused on retrieval-augmented generation and NLP.",
        "Education",
        "BS in Computer Science, FAST-NUCES Islamabad (2022 - 2026)",
        "Research Interests",
        "Natural Language Processing, Information Retrieval, RAG",
        "Technical Skills",
        "Python, PyTorch, PostgreSQL, FastAPI",
    ]:
        c.drawString(50, y, ln)
        y -= 16
    c.save()
    return buf.getvalue()


def _test_corpus() -> Corpus:
    corpus = Corpus.__new__(Corpus)
    corpus.dir = None
    corpus.institutions = [{"id": "I185261750", "name": "University of Toronto", "country": "CA"}]
    corpus.professors = {
        "P0001": Professor(
            id="P0001",
            openalex_id="A1",
            name="Prof. Grounded NLP",
            institution_id="I185261750",
            institution="University of Toronto",
            country="CA",
            works_count=100,
            last_pub_year=2025,
            topics=[{"id": "T1", "name": "Natural Language Processing"}, {"id": "T2", "name": "Information Retrieval"}],
        ),
        "P0002": Professor(
            id="P0002",
            openalex_id="A2",
            name="Prof. Old Systems",
            institution_id="I185261750",
            institution="University of Toronto",
            country="CA",
            works_count=60,
            last_pub_year=2019,
            topics=[{"id": "T3", "name": "Operating Systems"}],
        ),
    }
    corpus.papers_by_professor = {
        "P0001": [
            Paper(
                id="W1234567",
                professor_id="P0001",
                title="Hybrid Retrieval for Academic Discovery",
                abstract="We evaluate BM25 and dense retrieval for scientific question answering.",
                year=2025,
            )
        ],
        "P0002": [
            Paper(
                id="W7654321",
                professor_id="P0002",
                title="Legacy Kernel Scheduling",
                abstract="Kernel scheduling algorithms for multicore processors.",
                year=2019,
            )
        ],
    }
    corpus.papers = {p.id: p for ps in corpus.papers_by_professor.values() for p in ps}
    corpus.seeds = []
    corpus._docs = {}
    return corpus


def test_end_to_end_f1_f2_f3_and_delete_my_data(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(config, "UPLOADS", tmp_path / "uploads")
    config.UPLOADS.mkdir(parents=True, exist_ok=True)
    repo = Repository(tmp_path / "test.sqlite3")
    svc = ProspectService(repo=repo, corpus=_test_corpus())
    monkeypatch.setattr(api, "service", svc)

    client = TestClient(api.app)

    # Health & institutions
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["professors"] == 2

    r_inst = client.get("/api/institutions")
    assert r_inst.status_code == 200
    assert r_inst.json()[0]["id"] == "I185261750"

    # Reject non-PDF upload
    r_bad = client.post("/api/profiles", files={"file": ("cv.txt", b"hello", "text/plain")})
    assert r_bad.status_code == 415

    # F1: Upload valid PDF CV
    r_prof = client.post("/api/profiles", files={"file": ("cv.pdf", _sample_pdf_bytes(), "application/pdf")})
    assert r_prof.status_code == 200
    prof_row = r_prof.json()
    pid = prof_row["id"]
    assert prof_row["data"]["name"] == "Mishal Fatima"
    assert (config.UPLOADS / f"{pid}.pdf").exists()

    # Confirm profile
    r_conf = client.put(f"/api/profiles/{pid}/confirm", json=prof_row["data"])
    assert r_conf.status_code == 200
    assert r_conf.json()["confirmed"] is True

    # F2: Set targets
    r_tgt = client.put(
        f"/api/profiles/{pid}/targets",
        json={"institution_ids": ["I185261750"], "degree": "MS", "intake": "Fall 2027"},
    )
    assert r_tgt.status_code == 200

    # F3: Build shortlist with BM25 (fast & offline; patch rank_papers to avoid torch DLL load in CI)
    from prospect import explain as explain_mod
    monkeypatch.setattr(explain_mod, "evidence_for", lambda prof, papers, k=3: papers[:k])
    r_sl = client.post(f"/api/profiles/{pid}/shortlist", json={"method": "bm25", "top": 2})
    assert r_sl.status_code == 200
    shortlist = r_sl.json()
    assert len(shortlist) == 1
    assert shortlist[0]["professor"]["id"] == "P0001"
    assert shortlist[0]["professor"]["inactive"] is False

    # R8: Delete-my-data cascades across all tables and deletes uploaded CV file
    r_del = client.delete(f"/api/profiles/{pid}")
    assert r_del.status_code == 200
    del_body = r_del.json()
    assert del_body["deleted"] is True
    assert del_body["file_deleted"] is True
    assert del_body["rows_deleted"]["profiles"] == 1
    assert del_body["rows_deleted"]["shortlists"] == 1
    assert not (config.UPLOADS / f"{pid}.pdf").exists()

    # Profile must now be 404
    assert client.get(f"/api/profiles/{pid}").status_code == 404
    repo.conn.close()
