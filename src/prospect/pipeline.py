"""Application service: the complete F1-F6 path.

CV -> confirmed profile -> targets -> agent discovery -> hybrid ranking ->
cited explanation -> verified email -> Gmail draft (never sent).
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import config
from .agent import DiscoveryAgent
from .calendar import CalendarClient
from .corpus import Corpus, Professor
from .cv import extract_profile, extract_profile_from_pdf, extract_text
from .db import Repository, get_repository
from .draft import draft_email
from .explain import generate_explanation
from .gmail import GmailClient
from .replies import classify_reply
from .retrieval import ProfessorIndex
from .schemas import EmailDraft, Profile, TargetSelection
from .verify import Verifier

REPLY_STATUS = {
    "interested": "replied_interested",
    "apply_formally": "replied_apply",
    "no_funding": "replied_no_funding",
    "decline": "replied_decline",
    "auto_reply": "replied_auto",
}


def _minmax(values: list[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi - lo < 1e-9:
        return [1.0 for _ in values]
    return [(v - lo) / (hi - lo) for v in values]


class ProspectService:
    def __init__(
        self,
        repo: Repository | None = None,
        corpus: Corpus | None = None,
        gmail: GmailClient | None = None,
    ):
        self.repo = repo or get_repository()
        self.corpus = corpus or Corpus()
        self.agent = DiscoveryAgent(self.corpus)
        self.gmail = gmail or GmailClient()
        self.calendar = CalendarClient()
        self.verifier = Verifier()

    # ----------------------------------------------------------------------- F1
    def create_profile(self, pdf_bytes: bytes, filename: str, user_id: str = "") -> dict:
        user_id = user_id or self.repo.ensure_demo_user()
        text = extract_text(pdf_bytes)
        profile, meta = extract_profile_from_pdf(pdf_bytes, text=text)
        pid = self.repo.create_profile(user_id, filename, text or "[scanned-pdf]", profile.model_dump(), meta.__dict__)
        upload_path = config.UPLOADS / f"{pid}.pdf"
        upload_path.write_bytes(pdf_bytes)
        return self.repo.get_profile(pid)

    def delete_profile(self, profile_id: str) -> dict:
        """Delete all DB rows and uploaded CV files for a profile (Requirement R8)."""
        if not self.repo.get_profile(profile_id):
            raise ValueError("profile not found")
        counts = self.repo.delete_profile(profile_id)
        file_deleted = False
        upload_path = config.UPLOADS / f"{profile_id}.pdf"
        if upload_path.exists():
            upload_path.unlink()
            file_deleted = True
        return {"deleted": True, "profile_id": profile_id, "rows_deleted": counts, "file_deleted": file_deleted}

    def confirm_profile(self, profile_id: str, data: dict) -> dict:
        profile = Profile(**data)
        self.repo.update_profile(profile_id, profile.model_dump(), confirmed=True)
        return self.repo.get_profile(profile_id)

    # ----------------------------------------------------------------------- F2
    def set_targets(self, profile_id: str, data: dict) -> dict:
        targets = TargetSelection(**data)
        self.repo.save_targets(profile_id, targets.model_dump())
        return targets.model_dump()

    # ----------------------------------------------------------------------- F3
    def build_shortlist(
        self,
        profile_id: str,
        method: str = "hybrid_rerank",
        top: int = 10,
        explain_top: int = 5,
    ) -> list[dict]:
        profile_row = self.repo.get_profile(profile_id)
        if not profile_row:
            raise ValueError("profile not found")
        targets_row = self.repo.get_targets(profile_id)
        targets = TargetSelection(**(targets_row or {}))
        profile = Profile(**profile_row["data"])

        trace = self.agent.run(profile, targets, use_llm=True)
        discovered = [p.id for p in trace.professors if p.id in self.corpus.professors]
        candidates = discovered or self.corpus.candidate_ids(targets.institution_ids)
        if not candidates:
            candidates = list(self.corpus.professors)
        index = ProfessorIndex(self.corpus, candidates)
        ranked = index.rank(profile.search_text(), method=method, k=top)
        raw = [s for _, s in ranked]
        fits = _minmax(raw)
        now_year = datetime.now(timezone.utc).year
        items = []
        for (pid, _), fit in zip(ranked, fits):
            prof = self.corpus.professors[pid]
            inactive = prof.is_inactive(now_year)
            recency = 0.5 ** (max(0, now_year - prof.last_pub_year) / config.RECENCY_HALF_LIFE_YEARS)
            activity = min(1.0, prof.works_count / config.ACTIVITY_SATURATION)
            score = (
                config.SCORE_WEIGHTS["fit"] * fit
                + config.SCORE_WEIGHTS["recency"] * recency
                + config.SCORE_WEIGHTS["activity"] * activity
            )
            if inactive:
                # Safeguard (Section 11): down-rank authors with no paper in >3 years
                score *= 0.7
            prof_dict = prof.to_dict()
            prof_dict["inactive"] = inactive
            items.append(
                {
                    "professor": prof_dict,
                    "score": round(score, 4),
                    "fit": round(fit, 4),
                    "recency": round(recency, 4),
                    "activity": round(activity, 4),
                }
            )
        items.sort(key=lambda x: -x["score"])
        self.repo.replace_shortlist(profile_id, items, method)

        saved = self.repo.get_shortlist(profile_id)
        for row in saved[:explain_top]:
            if self.repo.get_explanation(row["id"]) is None:
                self.explain(row["id"])
        return self.repo.get_shortlist(profile_id)

    # ----------------------------------------------------------------------- F4
    def explain(self, shortlist_id: str) -> dict:
        item = self.repo.get_shortlist_item(shortlist_id)
        if not item:
            raise ValueError("shortlist item not found")
        prof = Professor(**item["professor"])
        papers = self.agent.papers_for(prof)
        profile_row = self.repo.get_profile(item["profile_id"])
        profile = Profile(**profile_row["data"])
        exp = generate_explanation(profile, prof, papers, self.verifier)
        self.repo.save_explanation(shortlist_id, exp.model_dump())
        return self.repo.get_explanation(shortlist_id)

    # ----------------------------------------------------------------------- F5
    def draft(self, shortlist_id: str, mode: str = "rag_verified") -> dict:
        item = self.repo.get_shortlist_item(shortlist_id)
        if not item:
            raise ValueError("shortlist item not found")
        prof = Professor(**item["professor"])
        papers = self.agent.papers_for(prof)
        profile_row = self.repo.get_profile(item["profile_id"])
        profile = Profile(**profile_row["data"])
        targets_row = self.repo.get_targets(item["profile_id"]) or {}
        result: EmailDraft = draft_email(
            profile,
            prof,
            papers,
            mode=mode,
            degree=targets_row.get("degree", "MS"),
            intake=targets_row.get("intake", "Fall 2027"),
            verifier=self.verifier,
        )
        did = self.repo.save_draft(shortlist_id, result.model_dump())
        return self.repo.get_draft(did)

    # ----------------------------------------------------------------------- F6
    def approve(self, draft_id: str, to: str = "") -> dict:
        draft = self.repo.get_draft(draft_id)
        if not draft:
            raise ValueError("draft not found")
        if draft["gmail_id"]:
            return draft
        receipt = self.gmail.create_draft(
            draft["subject"], draft["body"], to=to, draft_id=draft_id
        )
        self.repo._execute(
            "UPDATE drafts SET gmail_id=?, gmail_mode=? WHERE id=?",
            (receipt.id, receipt.mode, draft_id),
        )
        self.repo.ensure_outreach_for_draft(
            draft_id, gmail_thread_id=receipt.thread_id or ""
        )
        self.repo.log_event(
            draft_id,
            "gmail_draft_created",
            {"id": receipt.id, "mode": receipt.mode, "thread_id": receipt.thread_id},
        )
        return self.repo.get_draft(draft_id)

    # ----------------------------------------------------------------------- F7
    def mark_sent(self, outreach_id: str, sent_at: str = "", days: int = 10) -> dict:
        item = self.repo.get_outreach(outreach_id)
        if not item:
            raise ValueError("outreach item not found")
        sent_at = sent_at or datetime.now(timezone.utc).date().isoformat()
        receipt = self.calendar.create_followup(
            item.get("professor_name", "supervisor"),
            item.get("institution", ""),
            draft_id=item.get("draft_id", ""),
            days=days,
        )
        updated = self.repo.update_outreach(
            outreach_id,
            {
                "status": "sent",
                "sent_at": sent_at,
                "follow_up_at": receipt.date,
                "calendar_event_id": receipt.id,
                "next_action": f"Wait for a reply; follow up on {receipt.date} if there is none.",
            },
        )
        self.repo.log_event(
            item.get("draft_id"),
            "followup_scheduled",
            {"outreach_id": outreach_id, "date": receipt.date, "mode": receipt.mode},
        )
        return updated

    def sync_replies(self, profile_id: str) -> dict:
        """Read tracked threads and *suggest* a status; never change it silently."""
        updated = []
        for item in self.repo.list_outreach(profile_id):
            thread_id = item.get("gmail_thread_id") or ""
            if not thread_id:
                continue
            try:
                thread = self.gmail.get_thread(thread_id)
            except Exception as exc:  # noqa: BLE001
                updated.append({"id": item["id"], "error": f"{type(exc).__name__}: {exc}"})
                continue
            messages = thread.get("messages", [])
            if len(messages) < 2:
                updated.append({"id": item["id"], "messages": len(messages), "suggested": None})
                continue
            reply = messages[-1]
            prediction = classify_reply(reply.get("body") or reply.get("snippet", ""))
            suggested = REPLY_STATUS.get(prediction.label, "replied_interested")
            self.repo.update_outreach(
                item["id"],
                {
                    "reply_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "suggested_reply_label": prediction.label,
                    "suggested_status": suggested,
                    "next_action": prediction.next_action,
                },
            )
            self.repo.log_event(
                item.get("draft_id"),
                "reply_classified",
                {
                    "outreach_id": item["id"],
                    "label": prediction.label,
                    "confidence": prediction.confidence,
                    "suggested_status": suggested,
                },
            )
            updated.append(
                {
                    "id": item["id"],
                    "messages": len(messages),
                    "suggested": suggested,
                    "label": prediction.label,
                    "confidence": prediction.confidence,
                    "next_action": prediction.next_action,
                }
            )
        return {"profile_id": profile_id, "updated": updated, "gmail_mode": self.gmail.mode}

    def confirm_reply(self, outreach_id: str, status: str, reply_label: str = "") -> dict:
        return self.repo.confirm_reply(outreach_id, status, reply_label)

    def update_outreach(self, outreach_id: str, fields: dict) -> dict:
        item = self.repo.get_outreach(outreach_id)
        if not item:
            raise ValueError("outreach item not found")
        return self.repo.update_outreach(outreach_id, fields)

    def classify_reply_text(self, text: str, method: str = "auto") -> dict:
        return classify_reply(text, method=method).to_dict()

    def delete_data(self, profile_id: str) -> dict:
        return self.repo.delete_profile_data(profile_id)

    def export_data(self, profile_id: str) -> dict:
        return self.repo.export_profile_data(profile_id)

    # ------------------------------------------------------------------ dashboard
    def dashboard(self, profile_id: str) -> dict:
        profile = self.repo.get_profile(profile_id)
        drafts = self.repo.drafts_for_profile(profile_id)
        shortlist = self.repo.get_shortlist(profile_id)
        outreach = self.repo.list_outreach(profile_id)
        statuses = {}
        for item in outreach:
            statuses[item.get("status", "unknown")] = statuses.get(item.get("status", "unknown"), 0) + 1
        return {
            "profile": profile,
            "shortlist": shortlist,
            "drafts": drafts,
            "outreach": outreach,
            "status_counts": statuses,
            "pending_replies": sum(1 for item in outreach if item.get("suggested_status")),
            "events": self.repo.events(50),
            "gmail_mode": self.gmail.mode,
            "calendar_mode": self.calendar.mode,
            "reminders": self.calendar.list_reminders()[:20],
        }
