"""FastAPI entry point for the F1-F6 PROSPECT demonstration."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .corpus import Corpus
from .observability import summarize_traces
from .pipeline import ProspectService
from .schemas import Profile, TargetSelection

MAX_CV_BYTES = 12 * 1024 * 1024
STATIC_DIR = Path(__file__).resolve().parents[2] / "static"

app = FastAPI(title="PROSPECT", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Constructed once per server process. The on-disk corpus can be populated by
# scripts/fetch_openalex.py; an empty corpus is still enough to open the UI.
service = ProspectService()


class ShortlistRequest(BaseModel):
    method: Literal["bm25", "dense", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    top: int = Field(default=10, ge=1, le=30)


class DraftRequest(BaseModel):
    mode: str = "rag_verified"


class ApproveRequest(BaseModel):
    to: str = ""


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    page = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(page)


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "professors": len(service.corpus.professors),
        "papers": len(service.corpus.papers),
        "llm": _provider_label(),
    }


def _provider_label() -> str:
    # Health checks must not trigger a model download or allocate GPU memory.
    return config.LLM_PROVIDER


@app.get("/api/observability/summary")
def observability_summary(limit: int = 500) -> dict:
    """Return p50/p95 latency, cost, failure/fallback rate, and prompt versions (C6/D7)."""
    return summarize_traces(limit=limit)


@app.get("/api/institutions")
def institutions() -> list[dict]:
    return service.corpus.institutions


@app.post("/api/profiles")
async def create_profile(file: Annotated[UploadFile, File()]) -> dict:
    filename = file.filename or "cv.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Upload a PDF CV.")
    content = await file.read(MAX_CV_BYTES + 1)
    if len(content) > MAX_CV_BYTES:
        raise HTTPException(status_code=413, detail="CV must be 12 MB or smaller.")
    if not content.startswith(b"%PDF"):
        raise HTTPException(status_code=415, detail="The uploaded file is not a PDF.")
    try:
        return service.create_profile(content, Path(filename).name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"Could not parse this CV: {exc}") from exc


@app.get("/api/profiles/{profile_id}")
def get_profile(profile_id: str) -> dict:
    row = service.repo.get_profile(profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return row


@app.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: str) -> dict:
    """Delete all database rows and uploaded CV files for a profile (Requirement R8)."""
    try:
        return service.delete_profile(profile_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.put("/api/profiles/{profile_id}/confirm")
def confirm_profile(profile_id: str, data: Profile) -> dict:
    if not service.repo.get_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile not found.")
    return service.confirm_profile(profile_id, data.model_dump())


@app.put("/api/profiles/{profile_id}/targets")
def set_targets(profile_id: str, data: TargetSelection) -> dict:
    if not service.repo.get_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile not found.")
    return service.set_targets(profile_id, data.model_dump())


@app.post("/api/profiles/{profile_id}/shortlist")
def build_shortlist(profile_id: str, request: ShortlistRequest) -> list[dict]:
    try:
        rows = service.build_shortlist(
            profile_id, method=request.method, top=request.top
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Shortlist failed: {exc}") from exc
    if not rows:
        raise HTTPException(
            status_code=422,
            detail="No supervisors were found. Check the corpus and target institutions.",
        )
    return rows


@app.post("/api/shortlists/{shortlist_id}/explain")
def explain(shortlist_id: str) -> dict:
    try:
        return service.explain(shortlist_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/shortlists/{shortlist_id}/draft")
def draft(shortlist_id: str, request: DraftRequest) -> dict:
    if request.mode not in {"no_retrieval", "rag", "rag_verified"}:
        raise HTTPException(status_code=422, detail="Unsupported draft mode.")
    try:
        return service.draft(shortlist_id, mode=request.mode)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/drafts/{draft_id}/approve")
def approve(draft_id: str, request: ApproveRequest) -> dict:
    """Create a Gmail draft after the user presses the approval button. Never sends."""
    try:
        return service.approve(draft_id, to=request.to.strip())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not create Gmail draft: {exc}") from exc


@app.get("/api/profiles/{profile_id}/dashboard")
def dashboard(profile_id: str) -> dict:
    if not service.repo.get_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile not found.")
    return service.dashboard(profile_id)
