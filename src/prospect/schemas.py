"""Pydantic schemas: every model output is validated before it reaches code."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Education(BaseModel):
    degree: str = ""
    field: str = ""
    institution: str = ""
    year: str = ""


class Profile(BaseModel):
    """The structured student profile produced by F1."""

    name: str = ""
    email: str = ""
    degree_goal: str = "MS"
    research_interests: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    publications: list[str] = Field(default_factory=list)
    experience: list[str] = Field(default_factory=list)
    summary: str = ""

    @field_validator("research_interests", "skills", "publications", "experience", mode="before")
    @classmethod
    def _as_list(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [x.strip() for x in v.replace(";", ",").split(",") if x.strip()]
        return v

    def search_text(self) -> str:
        parts = [
            " ".join(self.research_interests),
            " ".join(self.skills),
            self.summary,
            " ".join(p for p in self.publications),
            " ".join(f"{e.degree} {e.field}" for e in self.education),
        ]
        return " . ".join(p for p in parts if p)


class TargetSelection(BaseModel):
    countries: list[str] = Field(default_factory=list)
    institution_ids: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    degree: str = "MS"
    intake: str = "Fall 2027"


class PaperOut(BaseModel):
    id: str
    title: str
    abstract: str = ""
    year: int | None = None
    doi: str | None = None
    venue: str | None = None
    cited_by_count: int = 0


class ProfessorOut(BaseModel):
    id: str
    name: str
    institution: str
    country: str = ""
    openalex_id: str = ""
    orcid: str | None = None
    homepage: str | None = None
    topics: list[dict] = Field(default_factory=list)
    last_pub_year: int = 0
    works_count: int = 0
    h_index: int = 0


class Citation(BaseModel):
    paper_id: str
    title: str
    year: int | None = None
    url: str | None = None


class FitExplanation(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)
    verified: bool = False
    unsupported_sentences: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    cost_usd: float = 0.0


class Claim(BaseModel):
    text: str
    paper_ids: list[str] = Field(default_factory=list)
    supported: bool | None = None
    support_score: float = 0.0
    reason: str = ""
    evidence_sentence: str = ""


class EmailDraft(BaseModel):
    subject: str
    body: str
    claims: list[Claim] = Field(default_factory=list)
    unsupported: int = 0
    verified: bool = False
    regenerated: bool = False
    banned_phrases: list[str] = Field(default_factory=list)
    word_count: int = 0
    mode: Literal["no_retrieval", "rag", "rag_verified"] = "rag_verified"
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


class ShortlistItem(BaseModel):
    professor: ProfessorOut
    rank: int
    score: float
    fit: float
    recency: float
    activity: float
    explanation: FitExplanation | None = None


class DiscoveryStep(BaseModel):
    step: int
    tool: str
    arguments: dict
    observation: str
    n_results: int = 0


class DiscoveryTrace(BaseModel):
    steps: list[DiscoveryStep] = Field(default_factory=list)
    professors: list[ProfessorOut] = Field(default_factory=list)
    success: bool = False
    error: str = ""
