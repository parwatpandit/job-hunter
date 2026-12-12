import re
import sys
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from app.db import Session, Company, init_db

HEADERS = {"User-Agent": "job-hunter (personal job search)"}

LEGAL = {"limited", "ltd", "plc", "llp", "lp", "uk", "the", "co", "company", "group", "holdings"}
GENERIC = {"software", "solutions", "services", "technologies", "technology", "tech",
           "systems", "digital", "consulting", "consultancy", "labs", "global", "international", "it"}


def slugs(name):
    text = name.lower().replace("&", " and ")
    words = [w for w in re.sub(r"[^a-z0-9 ]", " ", text).split() if w not in LEGAL]
    if not words:
        return []
    core = [w for w in words if w not in GENERIC] or words

    out = []
    for ws in (words, core):
        for s in ("".join(ws), "-".join(ws)):
            if len(s) >= 3 and s not in out:
                out.append(s)
    return out[:4]


def get(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def greenhouse(slug):
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    return isinstance(d, dict) and "jobs" in d


def lever(slug):
    for host in ("api.lever.co", "api.eu.lever.co"):
        if isinstance(get(f"https://{host}/v0/postings/{slug}?mode=json"), list):
            return True
    return False


def ashby(slug):
    d = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    return isinstance(d, dict) and "jobs" in d


def workable(slug):
    d = get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}")
    return isinstance(d, dict) and "jobs" in d


def smartrecruiters(slug):
    d = get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=1")
    return isinstance(d, dict) and d.get("totalFound", 0) > 0


CHECKS = [
    ("greenhouse", greenhouse),
    ("lever", lever),
    ("ashby", ashby),
    ("workable", workable),
    ("smartrecruiters", smartrecruiters),
]


def detect(name):
    for slug in slugs(name):
        for ats, check in CHECKS:
            if check(slug):
                return ats, slug
    return None, None


def run(batch=500, workers=20):
    init_db()
    found = 0

    with Session() as s:
        todo = s.query(Company).filter(Company.checked_at.is_(None)).limit(batch).all()
        print(f"checking {len(todo)} companies...")

        with ThreadPoolExecutor(workers) as pool:
            futures = {pool.submit(detect, c.name): c for c in todo}
            for i, f in enumerate(as_completed(futures), 1):
                c = futures[f]
                ats, slug = f.result()
                c.checked_at = datetime.utcnow()
                if ats:
                    c.ats, c.ats_slug = ats, slug
                    found += 1
                    print(f"  found: {c.name} -> {ats}/{slug}")
                if i % 100 == 0:
                    print(f"  {i}/{len(todo)} checked")
                    s.commit()

        s.commit()
        total = s.query(Company).filter(Company.ats.isnot(None)).count()

    print(f"career pages found this run: {found} | total so far: {total}")


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 500)