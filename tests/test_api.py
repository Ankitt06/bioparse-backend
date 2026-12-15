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
