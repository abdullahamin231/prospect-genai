"""Fetch a reproducible pilot corpus from OpenAlex (CC0).

Builds three artefacts used by PROSPECT and by the T1 evaluation:

    data/institutions.json   target universities
    data/professors.jsonl    professors with aggregated topics and metrics
    data/papers.jsonl        up to 8 recent papers per professor
    data/seeds.jsonl         held-out works used to build student profiles

The corpus is a *pilot*: 10 universities, computer-science works since 2022.
Run:  python scripts/fetch_openalex.py
"""

from __future__ import annotations

import json
import argparse
import os
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MAILTO = os.getenv("OPENALEX_MAILTO", "prospect-demo@example.com")
BASE = "https://api.openalex.org"

UNIVERSITIES = [
    "University of Toronto",
    "University of British Columbia",
    "McGill University",
    "University of Waterloo",
    "ETH Zurich",
    "Technical University of Munich",
    "University of Edinburgh",
    "Imperial College London",
    "National University of Singapore",
    "University of Melbourne",
]

WORKS_PER_UNI = 700
PROFS_PER_UNI = 60
PAPERS_PER_PROF = 8
SEEDS = 60
FIELD_CS = 17  # OpenAlex field id for Computer Science


def get(url: str, params: dict | None = None) -> dict:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(
        url, headers={"User-Agent": f"prospect-a3 (mailto:{MAILTO})"}
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as exc:  # noqa: BLE001
            if attempt == 3:
                raise
            print(f"  retry {attempt + 1}: {exc}")
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def short_id(url: str | None) -> str | None:
    return url.rsplit("/", 1)[-1] if url else None


def abstract_from_inverted(inv: dict | None) -> str:
    if not inv:
        return ""
    positions: list[tuple[int, str]] = []
    for word, idxs in inv.items():
        positions.extend((i, word) for i in idxs)
    positions.sort()
    return " ".join(w for _, w in positions)


def resolve_institutions(universities: list[str]) -> list[dict]:
    out = []
    for name in universities:
        r = get(f"{BASE}/institutions", {"search": name, "per-page": 1})
        hit = r["results"][0]
        out.append(
            {
                "id": short_id(hit["id"]),
                "name": hit["display_name"],
                "country": hit["country_code"],
                "homepage": hit.get("homepage_url"),
                "works_count": hit.get("works_count", 0),
            }
        )
        print(f"institution {hit['display_name']} -> {short_id(hit['id'])}")
        time.sleep(0.12)
    return out


def fetch_works(inst_id: str, limit: int) -> list[dict]:
    works: list[dict] = []
    cursor = "*"
    select = ",".join(
        [
            "id",
            "title",
            "publication_year",
            "publication_date",
            "doi",
            "authorships",
            "topics",
            "primary_topic",
            "abstract_inverted_index",
            "primary_location",
            "cited_by_count",
        ]
    )
    while cursor and len(works) < limit:
        page = min(200, limit - len(works))
        r = get(
            f"{BASE}/works",
            {
                "filter": (
                    f"authorships.institutions.id:{inst_id},"
                    f"primary_topic.field.id:{FIELD_CS},"
                    "from_publication_date:2022-01-01,has_abstract:true"
                ),
                "per-page": page,
                "cursor": cursor,
                "select": select,
                "sort": "publication_date:desc",
            },
        )
        works.extend(r["results"])
        cursor = r["meta"].get("next_cursor")
        time.sleep(0.12)
        if not r["results"]:
            break
    return works[:limit]


def fetch_authors(author_ids: list[str]) -> dict[str, dict]:
    meta: dict[str, dict] = {}
    for i in range(0, len(author_ids), 50):
        chunk = author_ids[i : i + 50]
        print(f"  fetching authors: {chunk[:5]}..." if len(chunk) > 5 else f"  fetching authors: {chunk}")
        try:
            r = get(
                f"{BASE}/authors",
                {
                    "filter": "id:" + "|".join(chunk),
                    "per-page": 50,
                    "select": (
                        "id,display_name,orcid,works_count,cited_by_count,"
                        "last_known_institutions,topics,summary_stats,homepage_url"
                    ),
                },
            )
            for a in r["results"]:
                meta[short_id(a["id"])] = a
            print(f"  author metadata {len(meta)}/{len(author_ids)}")
        except Exception as e:
            print(f"  error fetching chunk: {e}")
            # Try individual requests for this chunk
            for aid in chunk:
                try:
                    r = get(
                        f"{BASE}/authors/{aid}",
                        {"select": "id,display_name,orcid,works_count,cited_by_count,last_known_institutions,topics,summary_stats,homepage_url"},
                    )
                    meta[short_id(r["id"])] = r
                except Exception as e2:
                    print(f"    failed for {aid}: {e2}")
        time.sleep(0.12)
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quick", action="store_true",
        help="Build a smaller two-university dataset for a short local demo.",
    )
    parser.add_argument("--universities", type=int, default=len(UNIVERSITIES))
    parser.add_argument("--works-per-university", type=int, default=WORKS_PER_UNI)
    parser.add_argument("--professors-per-university", type=int, default=PROFS_PER_UNI)
    parser.add_argument("--seeds", type=int, default=SEEDS)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    args = parser.parse_args()

    universities = UNIVERSITIES
    works_per_university = args.works_per_university
    profs_per_university = args.professors_per_university
    seed_limit = args.seeds
    if args.quick:
        universities = UNIVERSITIES[:2]
        works_per_university = min(works_per_university, 160)
        profs_per_university = min(profs_per_university, 12)
        seed_limit = min(seed_limit, 60)
    else:
        universities = UNIVERSITIES[: max(1, min(args.universities, len(UNIVERSITIES)))]
    data_dir = args.data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)

    institutions = resolve_institutions(universities)
    inst_by_id = {i["id"]: i for i in institutions}

    # 1. Collect works and count how often each author appears at each university.
    works_by_inst: dict[str, list[dict]] = {}
    author_counts: dict[str, Counter] = defaultdict(Counter)
    for inst in institutions:
        print(f"works: {inst['name']}")
        works = fetch_works(inst["id"], works_per_university)
        works_by_inst[inst["id"]] = works
        for w in works:
            for au in w.get("authorships", []):
                affs = {short_id(x["id"]) for x in au.get("institutions", [])}
                if inst["id"] in affs and au.get("author"):
                    author_id = short_id(au["author"]["id"])
                    if author_id:
                        author_counts[inst["id"]][author_id] += 1

    # 2. Select the most prolific authors per university.
    selected: list[tuple[str, str]] = []  # (author_id, institution_id)
    seen: set[str] = set()
    for inst in institutions:
        for author_id, _n in author_counts[inst["id"]].most_common(profs_per_university):
            if author_id not in seen:
                seen.add(author_id)
                selected.append((author_id, inst["id"]))
    print(f"selected {len(selected)} professors")

    author_meta = fetch_authors([a for a, _ in selected])

    # 3. Papers per professor come from the university work pool.
    prof_rows, paper_rows = [], []
    used_work_ids: set[str] = set()
    for author_id, inst_id in selected:
        meta = author_meta.get(author_id)
        if not meta or not meta.get("display_name"):
            continue
        papers = []
        for w in works_by_inst[inst_id]:
            if short_id(w["id"]) in used_work_ids:
                continue
            authors = {short_id(a["author"]["id"]) for a in w.get("authorships", []) if a.get("author")}
            if author_id not in authors:
                continue
            papers.append(w)
            if len(papers) >= PAPERS_PER_PROF:
                break
        if not papers:
            continue
        papers.sort(key=lambda w: w.get("publication_year") or 0, reverse=True)
        prof_id = f"P{len(prof_rows) + 1:04d}"
        topics = Counter()
        for w in papers:
            for t in w.get("topics") or []:
                topics[(short_id(t["id"]), t["display_name"])] += 1 + t.get("score", 0)
        top_topics = [
            {"id": tid, "name": name, "weight": round(weight, 3)}
            for (tid, name), weight in topics.most_common(8)
        ]
        prof_rows.append(
            {
                "id": prof_id,
                "openalex_id": author_id,
                "name": meta["display_name"],
                "institution_id": inst_id,
                "institution": inst_by_id[inst_id]["name"],
                "country": inst_by_id[inst_id]["country"],
                "orcid": meta.get("orcid"),
                "homepage": meta.get("homepage_url"),
                "works_count": meta.get("works_count", 0),
                "cited_by_count": meta.get("cited_by_count", 0),
                "h_index": (meta.get("summary_stats") or {}).get("h_index", 0),
                "last_pub_year": max((w.get("publication_year") or 0) for w in papers),
                "topics": top_topics,
            }
        )
        for w in papers:
            used_work_ids.add(short_id(w["id"]))
            paper_rows.append(
                {
                    "id": short_id(w["id"]),
                    "professor_id": prof_id,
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

    # 4. Held-out seed works for student profiles: recent works from the same
    #    universities whose authors did not become professors in the pool.
    seeds = []
    for inst in institutions:
        for w in works_by_inst[inst["id"]]:
            if short_id(w["id"]) in used_work_ids:
                continue
            authors = [short_id(a["author"]["id"]) for a in w.get("authorships", []) if a.get("author")]
            if not authors or any(a in seen for a in authors):
                continue
            seeds.append(
                {
                    "id": short_id(w["id"]),
                    "institution_id": inst["id"],
                    "title": w.get("title") or "",
                    "abstract": abstract_from_inverted(w.get("abstract_inverted_index")),
                    "year": w.get("publication_year"),
                    "topics": [
                        {"id": short_id(t["id"]), "name": t["display_name"], "score": t.get("score", 0)}
                        for t in (w.get("topics") or [])[:4]
                    ],
                }
            )
    seeds.sort(key=lambda s: s["year"] or 0, reverse=True)
    seeds = seeds[:seed_limit]

    for name, rows in [
        ("professors.jsonl", prof_rows),
        ("papers.jsonl", paper_rows),
        ("seeds.jsonl", seeds),
    ]:
        with (data_dir / name).open("w") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"wrote {len(rows):5d} rows -> {data_dir / name}")
    (data_dir / "institutions.json").write_text(json.dumps(institutions, indent=2))
    (data_dir / "manifest.json").write_text(
        json.dumps(
            {
                "source": "OpenAlex API (CC0)",
                "retrieved": time.strftime("%Y-%m-%d"),
                "field": "Computer Science (OpenAlex field 17)",
                "from_year": 2022,
                "universities": len(institutions),
                "professors": len(prof_rows),
                "papers": len(paper_rows),
                "seeds": len(seeds),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
