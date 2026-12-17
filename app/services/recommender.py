from collections import defaultdict
from typing import Optional, cast
from sqlalchemy.orm import Session
from ..models import AnonymizedPetCase, BreedCategory
from .reference_kb import get_reference_decision_support

MIN_COHORT_SIZE = 3


def generate_cohort_recommendations(db: Session, category: BreedCategory, complaints_query: str = "") -> dict:
    q = db.query(AnonymizedPetCase).filter(
        AnonymizedPetCase.species == category.species,
        AnonymizedPetCase.age_months.between(category.min_age_months, category.max_age_months),
    )
    if category.breed_filter:
        q = q.filter(AnonymizedPetCase.breed.ilike(f"%{category.breed_filter.strip()}%"))

    cases = q.all()
    n = len(cases)

    reference_support = get_reference_decision_support(
        species=cast(str, category.species),
        breed_filter=cast(Optional[str], category.breed_filter),
        min_age_months=cast(int, category.min_age_months),
        max_age_months=cast(int, category.max_age_months),
        complaints_query=complaints_query,
    )

    if n < MIN_COHORT_SIZE:
        return {
            "category": category.label,
            "suppressed": True,
            "sample_size": n,
            "message": f"Sparse cohort (n={n} < {MIN_COHORT_SIZE} anonymized pets). Verify more cases to unlock cohort patterns.",
            "tests": [],
            "treatments": [],
            "reference_support": reference_support,
        }

    query_terms = {c.strip().lower() for c in complaints_query.split(",") if c.strip()}
    test_stats = defaultdict(lambda: {"count": 0, "abnormal": 0})
    tx_stats = defaultdict(lambda: {"count": 0, "resolved": 0})

    for case in cases:
        case_complaints = {c.lower() for c in (case.complaints or [])}
        # Prioritise cases matching presenting complaints when provided
        if query_terms and case_complaints and not (query_terms & case_complaints):
            weight = 0.5
        else:
            weight = 1.0

        for t in case.tests or []:
            t_name = t["name"]
            test_stats[t_name]["count"] += 1
            if t.get("abnormal"):
                test_stats[t_name]["abnormal"] += 1

        for tx in case.treatments or []:
            tx_name = tx["name"]
            tx_stats[tx_name]["count"] += 1
            if tx.get("outcome") == "RESOLVED" and weight >= 0.5:
                tx_stats[tx_name]["resolved"] += 1

    tests = [
        {
            "name": name,
            "frequency": f"{v['count']}/{n}",
            "abnormal_yield_pct": round((v["abnormal"] / v["count"]) * 100, 1),
            "confidence_tier": "HIGH" if v["count"] >= 10 else "MODERATE",
        }
        for name, v in sorted(test_stats.items(), key=lambda item: item[1]["count"], reverse=True)
    ]

    treatments = [
        {
            "name": name,
            "used_in": f"{v['count']}/{n}",
            "resolved_pct": round((v["resolved"] / v["count"]) * 100, 1),
            "confidence_tier": "HIGH" if v["count"] >= 10 else "MODERATE",
        }
        for name, v in sorted(tx_stats.items(), key=lambda item: item[1]["resolved"], reverse=True)
    ]

    return {
        "disclaimer": "VETERINARY DECISION SUPPORT: Historical anonymized cohort patterns for DVM review only.",
        "category": category.label,
        "sample_size": n,
        "sparse_warning": n < 10,
        "tests": tests[:5],
        "treatments": treatments[:5],
        "reference_support": reference_support,
    }
