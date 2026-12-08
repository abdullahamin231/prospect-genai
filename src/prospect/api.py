"""FastAPI entry point for the PROSPECT product (F1-F8)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .auth import identity
from .corpus import Corpus
from .llm import provider_status
from .observability import summarize_traces
from .pipeline import ProspectService
from .rerank import rerank_available
from .retrieval import dense_available
from .schemas import Profile, TargetSelection

MAX_CV_BYTES = 12 * 1024 * 1024
STATIC_DIR = Path(__file__).resolve().parents[2] / "static"

app = FastAPI(title="PROSPECT", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
_origins = os.getenv(
    "PROSPECT_CORS_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000",
).split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins if o.strip()],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
    thread_id: str = ""


class ReplyClassifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    method: Literal["auto", "lexical", "llm", "zero_shot", "few_shot"] = "auto"


class OutreachUpdate(BaseModel):
    status: str | None = None
    sent_at: str | None = None
    follow_up_at: str | None = None
    reply_label: str | None = None
    next_action: str | None = None
    notes: str | None = None


class ConfirmReplyRequest(BaseModel):
    status: str
    reply_label: str = ""


class SentRequest(BaseModel):
    sent_at: str = ""
    days: int = Field(default=10, ge=1, le=60)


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
        "llm": config.LLM_PROVIDER,
        "providers": provider_status(),
        "retrieval": {
            "dense": dense_available(),
            "rerank": rerank_available(),
            "note": "Install the retrieval extra for dense search and reranking; BM25 always works.",
        },
        "gmail_mode": service.gmail.mode,
        "calendar_mode": service.calendar.mode,
    }


@app.get("/api/providers")
def providers() -> dict:
    return provider_status()


@app.get("/api/observability/summary")
def observability_summary(limit: int = 500) -> dict:
    """Return p50/p95 latency, cost, failure/fallback rate, and prompt versions (C6/D7)."""
    return summarize_traces(limit=limit)


@app.get("/api/institutions")
def institutions() -> list[dict]:
    return service.corpus.institutions


@app.post("/api/profiles")
async def create_profile(
    request: Request, file: Annotated[UploadFile, File()]
) -> dict:
    filename = file.filename or "cv.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Upload a PDF CV.")
    content = await file.read(MAX_CV_BYTES + 1)
    if len(content) > MAX_CV_BYTES:
        raise HTTPException(status_code=413, detail="CV must be 12 MB or smaller.")
    if not content.startswith(b"%PDF"):
        raise HTTPException(status_code=415, detail="The uploaded file is not a PDF.")
    who = identity(request)
    user_id = service.repo.get_or_create_user(who["email"], who.get("name", ""))
    try:
        return service.create_profile(content, Path(filename).name, user_id=user_id)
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


@app.get("/api/profiles/{profile_id}/outreach")
def outreach(profile_id: str) -> list[dict]:
    if not service.repo.get_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile not found.")
    return service.repo.list_outreach(profile_id)


@app.get("/api/outreach/{outreach_id}")
def outreach_item(outreach_id: str) -> dict:
    item = service.repo.get_outreach(outreach_id)
    if not item:
        raise HTTPException(status_code=404, detail="Outreach item not found.")
    return item


@app.patch("/api/outreach/{outreach_id}")
def update_outreach(outreach_id: str, request: OutreachUpdate) -> dict:
    try:
        return service.update_outreach(
            outreach_id, {k: v for k, v in request.model_dump().items() if v is not None}
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/outreach/{outreach_id}/sent")
def mark_sent(outreach_id: str, request: SentRequest) -> dict:
    try:
        return service.mark_sent(outreach_id, sent_at=request.sent_at, days=request.days)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not create reminder: {exc}") from exc


@app.post("/api/outreach/{outreach_id}/confirm-reply")
def confirm_reply(outreach_id: str, request: ConfirmReplyRequest) -> dict:
    try:
        return service.confirm_reply(outreach_id, request.status, request.reply_label)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/profiles/{profile_id}/sync-replies")
def sync_replies(profile_id: str) -> dict:
    if not service.repo.get_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile not found.")
    return service.sync_replies(profile_id)


@app.post("/api/replies/classify")
def classify_reply_endpoint(request: ReplyClassifyRequest) -> dict:
    return service.classify_reply_text(request.text, method=request.method)


@app.get("/api/profiles/{profile_id}/export")
def export_profile(profile_id: str) -> dict:
    try:
        return service.export_data(profile_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: str) -> dict:
    result = service.delete_data(profile_id)
    if not result.get("deleted"):
        raise HTTPException(status_code=404, detail=result.get("reason", "Profile not found."))
    return result


@app.get("/api/eval/summary")
def eval_summary() -> dict:
    """Read the latest evaluation dashboard produced by eval.run_eval."""
    path = config.RESULTS / "dashboard.json"
    if not path.exists():
        return {"available": False, "note": "Run python -m eval.run_eval --task all"}
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"Invalid dashboard.json: {exc}") from exc
    trace_path = config.RESULTS / "trace_summary.json"
    if trace_path.exists():
        try:
            trace = json.loads(trace_path.read_text())
            events = sum(int(v.get("events", 0)) for v in (trace.get("by_kind") or {}).values())
            def best(key: str, fallback: str) -> float:
                values = [
                    float(v.get(key) or v.get(fallback, 0))
                    for v in (trace.get("by_kind") or {}).values()
                ]
                return max(values, default=0)

            p50 = best("p50_latency_ms_success", "p50_latency_ms")
            p95 = best("p95_latency_ms_success", "p95_latency_ms")
            total_cost = sum(
                float(v.get("cost_usd", 0)) for v in (trace.get("by_kind") or {}).values()
            )
            failed = round(
                sum(
                    float(v.get("failure_rate", 0)) * int(v.get("events", 0))
                    for v in (trace.get("by_kind") or {}).values()
                )
            )
            trace.update(
                {
                    "events": events,
                    "p50_ms": p50,
                    "p95_ms": p95,
                    "total_cost_usd": total_cost,
                    "failed": failed,
                }
            )
            data["trace_summary"] = trace
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
    data["available"] = True
    return data


@app.get("/api/eval/examples/{task}")
def eval_examples(task: str, limit: int = 20) -> dict:
    allowed = {"t1", "t2", "f4", "t3", "t4"}
    if task not in allowed:
        raise HTTPException(status_code=404, detail="Unknown evaluation task.")
    path = config.RESULTS / f"{task}_examples.jsonl"
    if not path.exists():
        raise HTTPException(status_code=404, detail="No examples for this task yet.")
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines()[: max(1, min(limit, 100))]:
        if line.strip():
            rows.append(json.loads(line))
    return {"task": task, "rows": rows}

