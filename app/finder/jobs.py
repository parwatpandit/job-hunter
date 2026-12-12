import html
import re
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from app.db import Session, Company, Job, init_db

HEADERS = {"User-Agent": "job-hunter (personal job search)"}

UK = re.compile(r"\b(uk|united kingdom|gb|great britain|england|scotland|wales|northern ireland|"
                r"london|manchester|birmingham|leeds|bristol|edinburgh|glasgow|cambridge|oxford|"
                r"belfast|cardiff|liverpool|newcastle|sheffield|nottingham|reading|brighton|"
                r"milton keynes|emea|europe)\b", re.I)

SOFTWARE = re.compile(r"\b(software|developer|engineer|engineering|programmer|devops|sre|"
                      r"back[- ]?end|front[- ]?end|full[- ]?stack|data|machine learning|ml|ai|"
                      r"qa|test|platform|cloud|mobile|ios|android|web|python|java)\b", re.I)

SKIP = re.compile(r"\b(sales|account executive|recruit\w*|marketing|legal|finance|payroll)\b", re.I)


def get(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def clean(text):
    if not text:
        return None
    text = re.sub(r"<[^>]+>", " ", html.unescape(text))
    return re.sub(r"\s+", " ", text).strip()


def iso(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def ms(value):
    try:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OSError):
        return None


def make(ats, slug, jid, title, location, url, description=None, posted=None):
    return {
        "source": ats,
        "external_id": f"{ats}-{slug}-{jid}",
        "title": title or "",
        "location": location,
        "url": url or "",
        "description": description,
        "posted_at": posted,
    }


def greenhouse(slug):
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true") or {}
    return [make("greenhouse", slug, j["id"], j.get("title"), (j.get("location") or {}).get("name"),
                 j.get("absolute_url"), clean(j.get("content")), iso(j.get("updated_at")))
            for j in d.get("jobs", [])]


def lever(slug):
    for host in ("api.lever.co", "api.eu.lever.co"):
        d = get(f"https://{host}/v0/postings/{slug}?mode=json")
        if isinstance(d, list):
            return [make("lever", slug, j["id"], j.get("text"), (j.get("categories") or {}).get("location"),
                         j.get("hostedUrl"), j.get("descriptionPlain"), ms(j.get("createdAt")))
                    for j in d]
    return []


def ashby(slug):
    d = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}") or {}
    out = []
    for j in d.get("jobs", []):
        country = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")
        extra = [x.get("location") for x in j.get("secondaryLocations") or []]
        loc = ", ".join(filter(None, [j.get("location"), country, *extra, "remote" if j.get("isRemote") else None]))
        out.append(make("ashby", slug, j["id"], j.get("title"), loc, j.get("jobUrl"),
                        j.get("descriptionPlain"), iso(j.get("publishedAt"))))
    return out


def workable(slug):
    d = get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true") or {}
    out = []
    for j in d.get("jobs", []):
        loc = ", ".join(filter(None, [j.get("city"), j.get("country"), "remote" if j.get("telecommuting") else None]))
        out.append(make("workable", slug, j.get("shortcode"), j.get("title"), loc, j.get("url"),
                        clean(j.get("description")), iso(j.get("published_on") or j.get("created_at"))))
    return out


def smartrecruiters(slug):
    d = get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100") or {}
    out = []
    for j in d.get("content", []):
        l = j.get("location") or {}
        loc = ", ".join(filter(None, [l.get("city"), l.get("country"), "remote" if l.get("remote") else None]))
        out.append(make("smartrecruiters", slug, j["id"], j.get("name"), loc,
                        f"https://jobs.smartrecruiters.com/{slug}/{j['id']}", None, iso(j.get("releasedDate"))))
    return out


FETCHERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby,
            "workable": workable, "smartrecruiters": smartrecruiters}


def norm(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def wanted(job):
    title = job["title"]
    return (bool(UK.search(job.get("location") or ""))
            and bool(SOFTWARE.search(title))
            and not SKIP.search(title))


def run(workers=10):
    init_db()
    with Session() as s:
        companies = {(c.ats, c.ats_slug): (c.name, c.number)
                     for c in s.query(Company).filter(Company.ats.isnot(None))}
    print(f"reading {len(companies)} career pages...")

    found = []
    with ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(FETCHERS[ats], slug): (ats, slug) for ats, slug in companies}
        for f in as_completed(futures):
            name, number = companies[futures[f]]
            try:
                jobs = f.result()
            except Exception as e:
                print(f"  {name}: failed ({e})")
                continue
            for j in jobs:
                j["company"] = name
                j["company_number"] = None if number.startswith("seed-") else number
                found.append(j)

    keep = [j for j in found if wanted(j)]

    added = 0
    with Session() as s:
        seen_ids = {x for (x,) in s.query(Job.external_id)}
        seen_keys = {norm(t) + "|" + norm(c) for t, c in s.query(Job.title, Job.company)}
        for j in keep:
            key = norm(j["title"]) + "|" + norm(j["company"])
            if j["external_id"] in seen_ids or key in seen_keys:
                continue
            s.add(Job(**j))
            seen_ids.add(j["external_id"])
            seen_keys.add(key)
            added += 1
        s.commit()
        total = s.query(Job).count()

    print(f"jobs on career pages: {len(found)} | uk software jobs: {len(keep)} | new: {added}")
    print(f"total jobs saved: {total}")


if __name__ == "__main__":
    run()