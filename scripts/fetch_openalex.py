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
API_KEY = os.getenv("OPENALEX_API_KEY", "").strip()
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
    query = dict(params or {})
    if API_KEY and "api_key" not in query:
        query["api_key"] = API_KEY
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"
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
    page_num = 1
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
    while len(works) < limit and page_num <= 50:
        per_page = min(200, limit - len(works))
        r = get(
            f"{BASE}/works",
            {
                "filter": (
                    f"authorships.institutions.id:{inst_id},"
                    f"primary_topic.field.id:{FIELD_CS},"
                    "from_publication_date:2022-01-01,has_abstract:true"
                ),
                "per-page": per_page,
                "page": page_num,
                "select": select,
                "sort": "publication_date:desc",
            },
        )
        batch = r.get("results", [])
        works.extend(batch)
        time.sleep(0.15)
        if len(batch) < per_page:
            break
        page_num += 1
    return works[:limit]


def fetch_authors(author_ids: list[str], fallback_names: dict[str, str] | None = None) -> dict[str, dict]:
    meta: dict[str, dict] = {}
    fallback_names = fallback_names or {}
    for i in range(0, len(author_ids), 25):
        chunk = author_ids[i : i + 25]
        try:
            r = get(
                f"{BASE}/authors",
                {
                    "filter": "id:" + "|".join(chunk),
                    "per-page": 50,
                    "select": (
                        "id,display_name,orcid,works_count,cited_by_count,"
                        "last_known_institutions,topics,summary_stats"
                    ),
                },
            )
            for a in r.get("results", []):
                meta[short_id(a["id"])] = a
            print(f"  author metadata {len(meta)}/{len(author_ids)}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"  author batch failed ({e}); using work-derived metadata for {len(chunk)} authors", flush=True)
            for aid in chunk:
                try:
                    r = get(
                        f"{BASE}/authors/{aid}",
                        {"select": "id,display_name,orcid,works_count,cited_by_count,last_known_institutions,topics,summary_stats"},
                    )
                    meta[short_id(r["id"])] = r
                except Exception as e2:
                    print(f"    failed for {aid}: {e2}")
                    if aid not in meta and aid in fallback_names:
                        meta[aid] = {
                            "id": f"https://openalex.org/{aid}",
                            "display_name": fallback_names[aid],
                            "works_count": 10,
                            "cited_by_count": 0,
                            "summary_stats": {"h_index": 0},
                        }
        time.sleep(0.15)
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
    author_names: dict[str, str] = {}
    for inst in institutions:
        print(f"works: {inst['name']}", flush=True)
        works = fetch_works(inst["id"], works_per_university)
        works_by_inst[inst["id"]] = works
        for w in works:
            for au in w.get("authorships", []):
                affs = {short_id(x["id"]) for x in au.get("institutions", [])}
                if inst["id"] in affs and au.get("author"):
                    author_id = short_id(au["author"]["id"])
                    if author_id:
                        author_counts[inst["id"]][author_id] += 1
                        if au["author"].get("display_name"):
                            author_names[author_id] = au["author"]["display_name"]

    # 2. Select the most prolific authors per university.
    selected: list[tuple[str, str]] = []  # (author_id, institution_id)
    seen: set[str] = set()
    for inst in institutions:
        for author_id, _n in author_counts[inst["id"]].most_common(profs_per_university):
            if author_id not in seen:
                seen.add(author_id)
                selected.append((author_id, inst["id"]))
    print(f"selected {len(selected)} professors", flush=True)

    author_meta = fetch_authors([a for a, _ in selected], fallback_names=author_names)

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
    #    Keep seeds balanced across institutions and verify at least one
    #    topic-overlapping professor exists in that institution so evaluation
    #    has usable examples across all universities.
    prof_topics_by_inst: dict[str, set[str]] = defaultdict(set)
    for prof in prof_rows:
        for t in prof.get("topics", []):
            if t.get("id"):
                prof_topics_by_inst[prof["institution_id"]].add(t["id"])

    seeds_by_inst: dict[str, list[dict]] = defaultdict(list)
    for inst in institutions:
        inst_topics = prof_topics_by_inst[inst["id"]]
        for w in works_by_inst[inst["id"]]:
            if short_id(w["id"]) in used_work_ids:
                continue
            authors = [short_id(a["author"]["id"]) for a in w.get("authorships", []) if a.get("author")]
            if not authors or any(a in seen for a in authors):
                continue
            w_topics = [
                {"id": short_id(t["id"]), "name": t["display_name"], "score": t.get("score", 0)}
                for t in (w.get("topics") or [])[:4]
            ]
            if not ({t["id"] for t in w_topics if t["id"]} & inst_topics):
                continue
            seeds_by_inst[inst["id"]].append(
                {
                    "id": short_id(w["id"]),
                    "institution_id": inst["id"],
                    "title": w.get("title") or "",
                    "abstract": abstract_from_inverted(w.get("abstract_inverted_index")),
                    "year": w.get("publication_year"),
                    "topics": w_topics,
                }
            )
        seeds_by_inst[inst["id"]].sort(key=lambda s: s["year"] or 0, reverse=True)

    # Round-robin across institutions for held-out test seeds and separate dev seeds
    seeds: list[dict] = []
    dev_seeds: list[dict] = []
    dev_limit = min(20, max(4, seed_limit // 3))
    inst_ids = [inst["id"] for inst in institutions]
    idx = 0
    while len(seeds) < seed_limit + dev_limit:
        added = False
        for inst_id in inst_ids:
            bucket = seeds_by_inst[inst_id]
            if idx < len(bucket):
                if len(seeds) < seed_limit:
                    seeds.append(bucket[idx])
                elif len(dev_seeds) < dev_limit:
                    dev_seeds.append(bucket[idx])
                added = True
                if len(seeds) >= seed_limit and len(dev_seeds) >= dev_limit:
                    break
        if not added:
            break
        idx += 1

    for name, rows in [
        ("professors.jsonl", prof_rows),
        ("papers.jsonl", paper_rows),
        ("seeds.jsonl", seeds),
        ("dev_seeds.jsonl", dev_seeds),
    ]:
        with (data_dir / name).open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"wrote {len(rows):5d} rows -> {data_dir / name}")
    (data_dir / "institutions.json").write_text(json.dumps(institutions, indent=2, ensure_ascii=False), encoding="utf-8")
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
                "dev_seeds": len(dev_seeds),
            },
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
