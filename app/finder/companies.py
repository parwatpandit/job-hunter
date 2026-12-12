import requests

from app.config import env
from app.db import Session, Company, init_db

URL = "https://api.company-information.service.gov.uk/advanced-search/companies"

# UK industry codes for software and IT companies
SOFTWARE_SIC = {
    "62011": "video game development",
    "62012": "business software development",
    "62020": "IT consultancy",
    "62090": "other IT services",
    "58290": "software publishing",
    "63110": "data processing and hosting",
}


def fetch(sic, limit=5000):
    params = {"sic_codes": sic, "company_status": "active", "size": limit}
    r = requests.get(URL, params=params, auth=(env("COMPANIES_HOUSE_KEY"), ""), timeout=60)
    r.raise_for_status()
    return r.json().get("items", [])


def run():
    init_db()
    added = 0

    with Session() as s:
        seen = {n for (n,) in s.query(Company.number)}

        for sic, label in SOFTWARE_SIC.items():
            try:
                items = fetch(sic)
            except Exception as e:
                print(f"{label}: failed ({e})")
                continue

            print(f"{label}: {len(items)} companies")
            for c in items:
                number = c.get("company_number")
                if not number or number in seen:
                    continue
                address = c.get("registered_office_address") or {}
                s.add(Company(
                    number=number,
                    name=c.get("company_name", ""),
                    town=address.get("locality"),
                    sic=sic,
                ))
                seen.add(number)
                added += 1

        s.commit()
        total = s.query(Company).count()

    print(f"new companies: {added} | total saved: {total}")


if __name__ == "__main__":
    run()
    