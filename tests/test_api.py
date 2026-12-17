import os
os.environ["DATABASE_URL"] = "sqlite:///./test_bioparse.db"

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_pet_ingest_reconcile_and_recommend_flow():
    # 1. Create Category
    cat_res = client.post(
        "/api/v1/categories",
        json={
            "label": "Senior Golden Retrievers",
            "species": "CANINE",
            "breed_filter": "Golden Retriever",
            "min_age_months": 72,
            "max_age_months": 180,
        },
    )
    assert cat_res.status_code == 200
    cat_id = cat_res.json()["category_id"]

    # 2. Create 3 Pets & Ingest + Approve Cases to satisfy k=3 threshold
    for i in range(3):
        pet_res = client.post(
            "/api/v1/pets",
            json={
                "name": f"Max-{i}",
                "species": "CANINE",
                "breed": "Golden Retriever",
                "age_months": 96,
                "sex": "NEUTERED_M",
            },
        )
        pet_id = pet_res.json()["pet_id"]

        ingest_res = client.post(
            f"/api/v1/ingest?pet_id={pet_id}",
            json={
                "pet_name": f"Max-{i}",
                "species": "CANINE",
                "breed": "Golden Retriever",
                "complaints": ["lethargy", "polydipsia"],
                "diagnoses": ["Chronic Kidney Disease"],
                "markers": [
                    {
                        "test_name": "Creatinine",
                        "value": 220.0,
                        "unit": "umol/L",
                        "reference_range": "0.5-1.5 mg/dL",
                        "flag": "HIGH",
                        "confidence": 0.85,
                    }
                ],
                "treatments": ["Renal Diet + Subcutaneous Fluids"],
            },
        )
        assert ingest_res.status_code == 200
        case_id = ingest_res.json()["case_id"]
        assert ingest_res.json()["review_status"] == "NEEDS_REVIEW"

        # Test 48h duplicate check on manual entry
        dup_res = client.post(
            "/api/v1/events/manual",
            json={
                "case_id": case_id,
                "event_type": "TREATMENT",
                "name": "Renal Diet + Subcutaneous Fluids",
                "details": {"dose": "150ml"},
            },
        )
        assert dup_res.json()["action"] == "MERGED_DUPLICATE"

        # Approve to anonymized KB
        app_res = client.post(f"/api/v1/cases/{case_id}/approve?outcome=RESOLVED")
        assert app_res.status_code == 200

    # 3. Query Cohort Recommendations
    rec_res = client.get(f"/api/v1/recommendations/{cat_id}?complaints=lethargy")
    body = rec_res.json()
    assert body["sample_size"] == 3
    assert body["tests"][0]["name"] == "Creatinine"
    assert body["treatments"][0]["name"] == "Renal Diet + Subcutaneous Fluids"
    assert body["sparse_warning"] is True
    assert body["reference_support"]["available"] is True
    assert body["reference_support"]["breed_matched"] == "Golden Retriever"


def test_idempotent_seeding_and_listings():
    from app.database import SessionLocal
    from app.seed import seed_categories

    db = SessionLocal()
    try:
        first_inserted = seed_categories(db)
        second_inserted = seed_categories(db)
        assert second_inserted == 0
        assert first_inserted >= 0
    finally:
        db.close()

    cats_res = client.get("/api/v1/categories")
    assert cats_res.status_code == 200
    labels = {c["label"] for c in cats_res.json()}
    assert "Golden Retriever (All Ages)" in labels
    assert "All Canines — Senior (84-240m)" in labels

    pets_res = client.get("/api/v1/pets")
    assert pets_res.status_code == 200
    assert len(pets_res.json()) >= 3


def test_sparse_cohort_and_reference_decision_support():
    cats_res = client.get("/api/v1/categories")
    cats = cats_res.json()
    beagle_cat = next(c for c in cats if c["label"] == "Beagle (All Ages)")

    rec_res = client.get(
        f"/api/v1/recommendations/{beagle_cat['category_id']}?complaints=unproductive retching, distended tense abdomen"
    )
    assert rec_res.status_code == 200
    body = rec_res.json()
    assert body["suppressed"] is True
    assert body["sample_size"] == 0
    ref = body["reference_support"]
    assert ref["available"] is True
    assert ref["breed_matched"] == "Beagle"
    assert len(ref["emergency_flags"]) >= 1
    assert any(f["emergency_id"] == "EM-GDV" for f in ref["emergency_flags"])
    assert len(ref["preventive_care"]) >= 1
    assert len(ref["references"]) >= 1
