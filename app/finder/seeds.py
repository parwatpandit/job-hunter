from app.db import Session, Company, init_db

# Well-known UK tech employers. Add any company you like to this list.
SEEDS = [
    "Monzo", "Revolut", "Wise", "Starling Bank", "OakNorth", "GoCardless",
    "Checkout.com", "TrueLayer", "Tide", "Zopa", "Cleo", "Curve", "Zilch",
    "Lendable", "Marshmallow", "Zego", "Cuvva", "Thought Machine", "Primer",
    "Yapily", "Paddle", "Onfido", "Quantexa", "Featurespace", "Snyk",
    "Darktrace", "Deliveroo", "Ocado", "Skyscanner", "Trainline", "Moonpig",
    "Depop", "Gousto", "Bloom and Wild", "Motorway", "Multiverse",
    "Octopus Energy", "Kraken Technologies", "Citymapper", "What3words", "Lyst",
    "Synthesia", "Wayve", "PhysicsX", "Faculty", "Signal AI", "Peak", "Beamery",
    "Improbable", "Yoto", "Cera", "Huma", "Ometria", "CMR Surgical",
]


def run():
    init_db()
    added = 0
    with Session() as s:
        existing = {n.lower() for (n,) in s.query(Company.name)}
        for name in SEEDS:
            if name.lower() in existing:
                continue
            s.add(Company(number=f"seed-{name.lower().replace(' ', '-')}", name=name))
            added += 1
        s.commit()
    print(f"added {added} known companies")


if __name__ == "__main__":
    run()