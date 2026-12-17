import json
from pathlib import Path
from sqlalchemy.orm import Session
from .database import SessionLocal
from .models import BreedCategory

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"

LIFE_STAGE_CATEGORIES = [
    {
        "label": "All Canines — Puppy (0-12m)",
        "species": "CANINE",
        "breed_filter": None,
        "min_age_months": 0,
        "max_age_months": 12,
    },
    {
        "label": "All Canines — Adult (12-84m)",
        "species": "CANINE",
        "breed_filter": None,
        "min_age_months": 12,
        "max_age_months": 84,
    },
    {
        "label": "All Canines — Senior (84-240m)",
        "species": "CANINE",
        "breed_filter": None,
        "min_age_months": 84,
        "max_age_months": 240,
    },
]


def seed_categories(db: Session, docs_dir: Path = DOCS_DIR) -> int:
    """Idempotently seed BreedCategory rows from docs/breeds_master.json."""
    existing_labels = {row[0] for row in db.query(BreedCategory.label).all()}
    to_insert: list[BreedCategory] = []

    for stage in LIFE_STAGE_CATEGORIES:
        if stage["label"] not in existing_labels:
            to_insert.append(BreedCategory(**stage))
            existing_labels.add(stage["label"])

    breeds_file = docs_dir / "breeds_master.json"
    if breeds_file.exists():
        with breeds_file.open("r", encoding="utf-8") as f:
            breeds = json.load(f)

        for b in breeds:
            breed_name = (b.get("breed_name") or "").strip()
            if not breed_name:
                continue
            label = f"{breed_name} (All Ages)"
            if label in existing_labels:
                continue

            max_years = b.get("lifespan_max_years") or 15
            to_insert.append(
                BreedCategory(
                    label=label,
                    species="CANINE",
                    breed_filter=breed_name,
                    min_age_months=0,
                    max_age_months=max(12, int(float(max_years) * 12)),
                )
            )
            existing_labels.add(label)

    if to_insert:
        db.add_all(to_insert)
        db.commit()

    return len(to_insert)


def run_seed() -> int:
    db = SessionLocal()
    try:
        return seed_categories(db)
    finally:
        db.close()


if __name__ == "__main__":
    inserted = run_seed()
    print(f"Seeded {inserted} new breed/life-stage categories.")
