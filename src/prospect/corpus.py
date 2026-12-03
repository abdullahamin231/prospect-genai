"""In-memory corpus of professors and papers (the OpenAlex pilot snapshot).

The same interface is used by the application, the discovery agent and the
evaluation harness, so ranking code cannot drift between demo and evaluation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .text import truncate


@dataclass
class Paper:
    id: str
    professor_id: str
    title: str
    abstract: str = ""
    year: int | None = None
    doi: str | None = None
    venue: str | None = None
    cited_by_count: int = 0
    topics: list[dict] = field(default_factory=list)

    @property
    def url(self) -> str | None:
        if self.doi:
            return self.doi if self.doi.startswith("http") else f"https://doi.org/{self.doi}"
        return f"https://openalex.org/{self.id}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "professor_id": self.professor_id,
            "title": self.title,
            "abstract": self.abstract,
            "year": self.year,
            "doi": self.doi,
            "venue": self.venue,
            "cited_by_count": self.cited_by_count,
            "topics": self.topics,
        }


@dataclass
class Professor:
    id: str
    openalex_id: str
    name: str
    institution_id: str
    institution: str
    country: str = ""
    orcid: str | None = None
    homepage: str | None = None
    works_count: int = 0
    cited_by_count: int = 0
    h_index: int = 0
    last_pub_year: int = 0
    topics: list[dict] = field(default_factory=list)
    inactive: bool = False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "openalex_id": self.openalex_id,
            "name": self.name,
            "institution_id": self.institution_id,
            "institution": self.institution,
            "country": self.country,
            "orcid": self.orcid,
            "homepage": self.homepage,
            "works_count": self.works_count,
            "cited_by_count": self.cited_by_count,
            "h_index": self.h_index,
            "last_pub_year": self.last_pub_year,
            "topics": self.topics,
        }

    @property
    def topic_names(self) -> list[str]:
        return [t["name"] for t in self.topics]

    def is_inactive(self, reference_year: int | None = None, max_gap_years: int = 3) -> bool:
        """Flag professors with no recorded publication in more than 3 years."""
        from datetime import datetime, timezone

        ref = reference_year or datetime.now(timezone.utc).year
        return self.last_pub_year <= 0 or (ref - self.last_pub_year) > max_gap_years


class Corpus:
    def __init__(self, data_dir: Path | None = None):
        self.dir = Path(data_dir or config.DATA)
        self.professors: dict[str, Professor] = {}
        self.papers: dict[str, Paper] = {}
        self.papers_by_professor: dict[str, list[Paper]] = {}
        self.seeds: list[dict] = []
        self.institutions: list[dict] = []
        self._docs: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        for row in self._read("professors.jsonl"):
            p = Professor(**row)
            self.professors[p.id] = p
            self.papers_by_professor[p.id] = []
        for row in self._read("papers.jsonl"):
            paper = Paper(**row)
            self.papers[paper.id] = paper
            self.papers_by_professor.setdefault(paper.professor_id, []).append(paper)
        for papers in self.papers_by_professor.values():
            papers.sort(key=lambda p: (p.year or 0, p.cited_by_count), reverse=True)
        self.seeds = self._read("seeds.jsonl")
        inst_path = self.dir / "institutions.json"
        if inst_path.exists():
            self.institutions = json.loads(inst_path.read_text(encoding="utf-8"))

    def _read(self, name: str) -> list[dict]:
        path = self.dir / name
        if not path.exists():
            return []
        with path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def __len__(self) -> int:
        return len(self.professors)

    def papers_for(self, professor_id: str, limit: int | None = None) -> list[Paper]:
        papers = self.papers_by_professor.get(professor_id, [])
        return papers[:limit] if limit else papers

    def document(self, professor_id: str) -> str:
        """Text indexed for T1: identity, topics, recent titles and abstracts."""
        if professor_id in self._docs:
            return self._docs[professor_id]
        p = self.professors[professor_id]
        parts = [
            p.name,
            p.institution,
            "Research topics: " + "; ".join(p.topic_names),
        ]
        for paper in self.papers_for(professor_id, 8):
            parts.append(f"{paper.title}. {truncate(paper.abstract, 900)}")
        doc = "\n".join(parts)
        self._docs[professor_id] = doc
        return doc

    def documents(self, ids: list[str]) -> list[str]:
        return [self.document(i) for i in ids]

    def candidate_ids(
        self,
        institution_ids: list[str] | None = None,
        topic_terms: list[str] | None = None,
    ) -> list[str]:
        """Deterministic filtering: target institutions, then topic terms."""
        ids = list(self.professors)
        if institution_ids:
            ids = [i for i in ids if self.professors[i].institution_id in institution_ids]
        if topic_terms:
            terms = {t.lower() for t in topic_terms}
            ids = [
                i
                for i in ids
                if terms & {t.lower() for t in self.professors[i].topic_names}
            ] or ids
        return ids
