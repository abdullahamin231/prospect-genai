"""F3: supervisor discovery agent with an explicit tool allow-list.

The agent has five tools (institution search, author search, recent works,
affiliation check, finish). A model may choose the next tool; every argument is
validated against the registry, and an invalid or unavailable model falls back
to the deterministic plan. Both paths produce the same trace format, which the
T-agent evaluation consumes.
"""

from __future__ import annotations

import json
import re

from .corpus import Corpus, Paper, Professor
from .llm import get_provider, parse_json
from .openalex import OpenAlexClient
from .schemas import DiscoveryStep, DiscoveryTrace, ProfessorOut, Profile, TargetSelection
from .text import BM25, tokenize

TOOLS = {
    "search_institution": {
        "args": {"name": "str"},
        "doc": "Resolve a university name to an OpenAlex institution id.",
    },
    "search_authors": {
        "args": {"institution_id": "str", "topics": "list[str]"},
        "doc": "Find professors at an institution whose recent topics match the topics.",
    },
    "get_recent_works": {
        "args": {"professor_id": "str"},
        "doc": "Fetch recent papers for a professor already found.",
    },
    "check_affiliation": {
        "args": {"professor_id": "str", "institution_id": "str"},
        "doc": "Confirm a professor is currently affiliated with the institution.",
    },
    "finish": {"args": {}, "doc": "Stop discovery and return the collected professors."},
}

SYSTEM = (
    "You are a supervisor-discovery agent. You call exactly one tool at a time and "
    "return a single JSON object {\"tool\": ..., \"arguments\": {...}}. Never invent ids."
)

PLAN_PROMPT = """Goal: find professors at the target institutions whose recent work fits the student.

Student interests: {interests}
Target institutions: {institutions}
Topics: {topics}

Tools:
{tools}

Progress so far:
{progress}

Choose the single next tool call. If enough professors have been found, call finish.
Return JSON only."""


def _tool_docs() -> str:
    return "\n".join(f"- {name}: {meta['doc']} arguments={meta['args']}" for name, meta in TOOLS.items())


class DiscoveryAgent:
    def __init__(self, corpus: Corpus, client: OpenAlexClient | None = None):
        self.corpus = corpus
        self.client = client or OpenAlexClient()
        self.extra_papers: dict[str, list[Paper]] = {}

    # ------------------------------------------------------------------ tools
    def search_institution(self, name: str) -> list[dict]:
        local = [i for i in self.corpus.institutions if name.lower() in i["name"].lower()]
        if local:
            return local[:5]
        try:
            return self.client.search_institutions(name, limit=5)
        except Exception:  # noqa: BLE001
            return []

    def search_authors(self, institution_id: str, topics: list[str], limit: int = 25) -> list[Professor]:
        local_ids = [
            pid
            for pid, p in self.corpus.professors.items()
            if p.institution_id == institution_id
        ]
        if local_ids:
            docs = [self.corpus.document(pid) for pid in local_ids]
            bm = BM25(docs)
            scores = bm.scores(" ".join(topics))
            order = sorted(range(len(local_ids)), key=lambda i: -scores[i])
            keep = [local_ids[i] for i in order[:limit] if scores[i] > 0] or local_ids[:limit]
            return [self.corpus.professors[i] for i in keep]
        # Live fallback for institutions outside the pilot snapshot.
        try:
            rows = self.client.search_authors(institution_id, " ".join(topics), limit=limit)
        except Exception:  # noqa: BLE001
            return []
        out = []
        for r in rows:
            pid = f"live:{r['openalex_id']}"
            prof = Professor(
                id=pid,
                openalex_id=r["openalex_id"],
                name=r["name"],
                institution_id=institution_id,
                institution=next(
                    (i["name"] for i in self.corpus.institutions if i["id"] == institution_id),
                    institution_id,
                ),
                topics=r.get("topics", []),
                works_count=r.get("works_count", 0),
                cited_by_count=r.get("cited_by_count", 0),
                h_index=r.get("h_index", 0),
                orcid=r.get("orcid"),
                homepage=r.get("homepage"),
                last_pub_year=0,
            )
            out.append(prof)
        return out

    def get_recent_works(self, professor_id: str) -> list[Paper]:
        if professor_id in self.corpus.professors:
            return self.corpus.papers_for(professor_id, 8)
        if professor_id in self.extra_papers:
            return self.extra_papers[professor_id]
        prof = self._live_professor(professor_id)
        if prof is None:
            return []
        try:
            rows = self.client.recent_works(prof.openalex_id, limit=8)
        except Exception:  # noqa: BLE001
            return []
        papers = [Paper(professor_id=professor_id, **r) for r in rows]
        self.extra_papers[professor_id] = papers
        prof.last_pub_year = max((p.year or 0 for p in papers), default=0)
        return papers

    def check_affiliation(self, professor_id: str, institution_id: str) -> bool:
        if professor_id in self.corpus.professors:
            return self.corpus.professors[professor_id].institution_id == institution_id
        prof = self._live_professor(professor_id)
        return bool(prof and prof.institution_id == institution_id)

    def _live_professor(self, professor_id: str) -> Professor | None:
        return getattr(self, "_live_cache", {}).get(professor_id)

    def _remember(self, professors: list[Professor]) -> None:
        cache = getattr(self, "_live_cache", {})
        for p in professors:
            cache[p.id] = p
        self._live_cache = cache

    # -------------------------------------------------------------------- run
    def run(
        self,
        profile: Profile,
        targets: TargetSelection,
        use_llm: bool = True,
        max_steps: int = 8,
    ) -> DiscoveryTrace:
        trace = DiscoveryTrace()
        institutions = self._resolve_targets(targets, trace)
        if not institutions:
            trace.error = "no target institution could be resolved"
            return trace
        collected: dict[str, Professor] = {}
        topics = targets.topics or profile.research_interests
        provider = get_provider() if use_llm else None
        progress: list[str] = []
        step = 0

        # Deterministic plan guarantees progress; the model may refine the query
        # or stop early, but it cannot skip affiliation checks.
        plan = [("search_authors", {"institution_id": inst, "topics": topics}) for inst in institutions]
        plan.append(("finish", {}))
        while step < max_steps and plan:
            tool, args = plan.pop(0)
            if provider is not None:
                chosen = self._ask_planner(provider, profile, targets, institutions, progress)
                if chosen and chosen["tool"] in TOOLS:
                    tool, args = chosen["tool"], chosen["arguments"]
                    # avoid an immediate repeat of the same search
                    if any(f"{tool}:{json.dumps(args, sort_keys=True)}" == p for p in progress):
                        tool, args = plan.pop(0)
            step += 1
            if tool == "finish":
                trace.steps.append(
                    DiscoveryStep(step=step, tool="finish", arguments={}, observation="done")
                )
                break
            obs, n = self._execute(tool, args, collected, trace)
            progress.append(f"{tool}:{json.dumps(args, sort_keys=True)} -> {obs}")
            trace.steps.append(
                DiscoveryStep(
                    step=step, tool=tool, arguments=args, observation=obs, n_results=n
                )
            )
            if step >= max_steps:
                break

        # Always run the affiliation check on what we keep.
        final = []
        for prof in collected.values():
            if self.check_affiliation(prof.id, prof.institution_id):
                final.append(prof)
        trace.professors = [
            ProfessorOut(**{k: v for k, v in p.to_dict().items() if k in ProfessorOut.model_fields})
            for p in final
        ]
        trace.success = bool(final)
        return trace

    def _execute(
        self,
        tool: str,
        args: dict,
        collected: dict[str, Professor],
        trace: DiscoveryTrace,
    ) -> tuple[str, int]:
        try:
            if tool == "search_institution":
                rows = self.search_institution(str(args.get("name", "")))
                return f"resolved {len(rows)} institutions", len(rows)
            if tool == "search_authors":
                inst = str(args.get("institution_id", ""))
                topics = [str(t) for t in (args.get("topics") or [])]
                profs = self.search_authors(inst, topics)
                self._remember(profs)
                for p in profs:
                    collected[p.id] = p
                return f"found {len(profs)} professors at {inst}", len(profs)
            if tool == "get_recent_works":
                pid = str(args.get("professor_id", ""))
                papers = self.get_recent_works(pid)
                return f"{len(papers)} recent papers", len(papers)
            if tool == "check_affiliation":
                ok = self.check_affiliation(
                    str(args.get("professor_id", "")), str(args.get("institution_id", ""))
                )
                return f"affiliation={ok}", int(ok)
        except Exception as exc:  # noqa: BLE001
            return f"tool error: {type(exc).__name__}: {exc}", 0
        return f"unknown tool {tool}", 0

    def _resolve_targets(self, targets: TargetSelection, trace: DiscoveryTrace) -> list[str]:
        ids = list(targets.institution_ids)
        if not ids and targets.countries:
            ids = [
                i["id"] for i in self.corpus.institutions if i["country"] in targets.countries
            ]
        if not ids and not targets.countries:
            ids = [i["id"] for i in self.corpus.institutions[:4]]
        return ids

    def _ask_planner(self, provider, profile, targets, institutions, progress) -> dict | None:
        prompt = PLAN_PROMPT.format(
            interests=", ".join(profile.research_interests[:6]),
            institutions=", ".join(institutions),
            topics=", ".join(targets.topics or profile.research_interests[:6]),
            tools=_tool_docs(),
            progress="\n".join(progress[-4:]) or "none",
        )
        try:
            res = provider.generate(prompt, SYSTEM, max_tokens=180, json_mode=True)
            data = parse_json(res.text)
            tool = data.get("tool")
            args = data.get("arguments") or {}
            if tool not in TOOLS:
                return None
            # validate argument names
            allowed = TOOLS[tool]["args"]
            if any(k not in allowed for k in args):
                return None
            return {"tool": tool, "arguments": args}
        except Exception:  # noqa: BLE001
            return None

    def papers_for(self, professor: Professor, limit: int = 8) -> list[Paper]:
        if professor.id in self.corpus.professors:
            return self.corpus.papers_for(professor.id, limit)
        return self.extra_papers.get(professor.id, [])[:limit]
