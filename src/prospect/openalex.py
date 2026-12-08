"""Live OpenAlex client used by the discovery agent for institutions outside
the pilot snapshot. Responses are cached on disk so demos are reproducible and
the daily API allowance is respected.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import config

BASE = "https://api.openalex.org"
MAILTO = os.getenv("OPENALEX_MAILTO", "prospect-demo@example.com")
API_KEY = os.getenv("OPENALEX_API_KEY", "").strip()


def short_id(url: str | None) -> str | None:
    return url.rsplit("/", 1)[-1] if url else None


def abstract_from_inverted(inv: dict | None) -> str:
    if not inv:
        return ""
    pos: list[tuple[int, str]] = []
    for word, idxs in inv.items():
        pos.extend((i, word) for i in idxs)
    pos.sort()
    return " ".join(w for _, w in pos)


class OpenAlexClient:
    def __init__(self, cache_dir: Path | None = None):
        self.cache = Path(cache_dir or config.DATA / "cache" / "openalex")
        self.cache.mkdir(parents=True, exist_ok=True)

    def _get(self, path: str, params: dict) -> dict:
        query = dict(params)
        if API_KEY and "api_key" not in query:
            query["api_key"] = API_KEY
        url = f"{BASE}/{path}?{urllib.parse.urlencode(query)}"
        key = hashlib.sha256(url.encode()).hexdigest()[:20]
        cached = self.cache / f"{key}.json"
        if cached.exists():
            return json.loads(cached.read_text(encoding="utf-8"))
        req = urllib.request.Request(
            url, headers={"User-Agent": f"prospect-a3 (mailto:{MAILTO})"}
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.load(r)
                cached.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                time.sleep(0.12)
                return data
            except Exception:  # noqa: BLE001
                if attempt == 2:
                    raise
                time.sleep(1.5 * (attempt + 1))
        return {}

    def search_institutions(self, name: str, limit: int = 5) -> list[dict]:
        r = self._get("institutions", {"search": name, "per-page": limit})
        return [
            {
                "id": short_id(x["id"]),
                "name": x["display_name"],
                "country": x.get("country_code"),
                "homepage": x.get("homepage_url"),
                "works_count": x.get("works_count", 0),
            }
            for x in r.get("results", [])
        ]

    def search_authors(self, institution_id: str, query: str, limit: int = 25) -> list[dict]:
        params = {
            "filter": f"last_known_institutions.id:{institution_id}",
            "search": query,
            "per-page": min(limit, 50),
            "select": "id,display_name,orcid,works_count,cited_by_count,last_known_institutions,topics,summary_stats",
        }
        r = self._get("authors", params)
        out = []
        for a in r.get("results", []):
            out.append(
                {
                    "openalex_id": short_id(a["id"]),
                    "name": a.get("display_name", ""),
                    "orcid": a.get("orcid"),
                    "homepage": a.get("homepage_url"),
                    "works_count": a.get("works_count", 0),
                    "cited_by_count": a.get("cited_by_count", 0),
                    "h_index": (a.get("summary_stats") or {}).get("h_index", 0),
                    "topics": [
                        {"id": short_id(t["id"]), "name": t["display_name"], "score": t.get("score", 0)}
                        for t in (a.get("topics") or [])[:6]
                    ],
                }
            )
        return out

    def recent_works(self, author_id: str, limit: int = 8) -> list[dict]:
        params = {
            "filter": f"author.id:{author_id},from_publication_date:2022-01-01,has_abstract:true",
            "per-page": limit,
            "sort": "publication_date:desc",
            "select": "id,title,publication_year,doi,abstract_inverted_index,primary_location,cited_by_count,topics",
        }
        r = self._get("works", params)
        out = []
        for w in r.get("results", []):
            out.append(
                {
                    "id": short_id(w["id"]),
                    "title": w.get("title") or "",
                    "abstract": abstract_from_inverted(w.get("abstract_inverted_index")),
                    "year": w.get("publication_year"),
                    "doi": w.get("doi"),
                    "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name"),
                    "cited_by_count": w.get("cited_by_count", 0),
                    "topics": [
                        {"id": short_id(t["id"]), "name": t["display_name"], "score": t.get("score", 0)}
                        for t in (w.get("topics") or [])[:4]
                    ],
                }
            )
        return out
