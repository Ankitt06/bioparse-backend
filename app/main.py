import os
import uuid
from contextlib import asynccontextmanager
from typing import cast
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from prometheus_fastapi_instrumentator import Instrumentator
import boto3

from .database import Base, SessionLocal, engine, get_db
from .models import Pet, ReportUpload, BreedCategory, PetCase, CaseEvent, AnonymizedPetCase
from .schemas import PetCreate, CategoryCreate, ManualEventCreate, VetReportExtraction
from .seed import seed_categories
from .services.unit_converter import normalize_unit, is_physiologically_plausible
from .services.deduplicator import reconcile_or_insert_event
from .services.recommender import generate_cohort_recommendations

Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = SessionLocal()
    try:
        seed_categories(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="BioParse AI v1 — Veterinary Clinical Intelligence",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app)

S3_BUCKET = os.getenv("S3_BUCKET_NAME", "")
AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
s3 = boto3.client("s3", region_name=AWS_REGION) if S3_BUCKET else None


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "v1-pets-postgres"}


# --- 1. PETS & EXTENSIBLE CATEGORIES ---
@app.post("/api/v1/pets")
def create_pet(data: PetCreate, db: Session = Depends(get_db)):
    pet = Pet(**data.model_dump())
    db.add(pet)
    db.commit()
    db.refresh(pet)
    return pet


@app.get("/api/v1/pets")
def list_pets(db: Session = Depends(get_db)):
    return db.query(Pet).all()


@app.post("/api/v1/categories")
def create_category(data: CategoryCreate, db: Session = Depends(get_db)):
    cat = BreedCategory(**data.model_dump())
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@app.get("/api/v1/categories")
def list_categories(db: Session = Depends(get_db)):
    return db.query(BreedCategory).all()


# --- 2. PDF PRE-SIGNED UPLOAD, STATUS POLLING & LAMBDA INGESTION ---
@app.post("/api/v1/reports/upload-url")
def get_upload_url(filename: str, pet_id: str, db: Session = Depends(get_db)):
    try:
        pet_uuid = uuid.UUID(pet_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid pet_id UUID")

    pet = db.query(Pet).filter(Pet.pet_id == pet_uuid).first()
    if not pet:
        raise HTTPException(status_code=404, detail="Pet not found")

    report_id = uuid.uuid4()
    key = f"uploads/{pet_id}/{report_id}_{filename}"

    upload_rec = ReportUpload(
        report_id=report_id,
        pet_id=pet_uuid,
        filename=filename,
        s3_key=key,
        status="PROCESSING",
    )
    db.add(upload_rec)
    db.commit()

    url = (
        s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": S3_BUCKET, "Key": key, "ContentType": "application/pdf"},
            ExpiresIn=600,
        )
        if s3
        else f"http://localhost/mock-s3/{key}"
    )
    return {"report_id": str(report_id), "upload_url": url}


@app.get("/api/v1/reports/{report_id}/status")
def get_upload_status(report_id: str, db: Session = Depends(get_db)):
    rec = db.query(ReportUpload).filter(ReportUpload.report_id == uuid.UUID(report_id)).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Upload record not found")
    return {
        "report_id": str(rec.report_id),
        "status": rec.status,
        "case_id": str(rec.case_id) if rec.case_id else None,
    }


@app.post("/api/v1/ingest")
def ingest_pdf_extraction(
    pet_id: str,
    data: VetReportExtraction,
    report_id: str | None = None,
    db: Session = Depends(get_db),
):
    pet = db.query(Pet).filter(Pet.pet_id == uuid.UUID(pet_id)).first()
    if not pet:
        raise HTTPException(status_code=404, detail="Pet not found")

    needs_review = any(m.confidence < 0.90 for m in data.markers)
    case = PetCase(
        pet_id=pet.pet_id,
        age_at_visit_months=pet.age_months,
        review_status="NEEDS_REVIEW" if needs_review else "VERIFIED",
        notes=f"PDF lab report ingested for {pet.name} ({pet.breed})",
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    for c in data.complaints:
        reconcile_or_insert_event(db, case.case_id, "COMPLAINT", c, "PDF_EXTRACT", {})

    for d in data.diagnoses:
        reconcile_or_insert_event(db, case.case_id, "DIAGNOSIS", d, "PDF_EXTRACT", {})

    for tx in data.treatments:
        reconcile_or_insert_event(db, case.case_id, "TREATMENT", tx, "PDF_EXTRACT", {})

    for m in data.markers:
        norm_val, norm_unit = normalize_unit(m.test_name, m.value, m.unit)
        if not is_physiologically_plausible(cast(str, pet.species), m.test_name, norm_val):
            case.review_status = "NEEDS_REVIEW"

        reconcile_or_insert_event(
            db=db,
            case_id=case.case_id,
            event_type="TEST_RESULT",
            name=m.test_name,
            source="PDF_EXTRACT",
            confidence=m.confidence,
            details={
                "value": norm_val,
                "unit": norm_unit,
                "original_value": m.value,
                "original_unit": m.unit,
                "ref": m.reference_range,
                "flag": m.flag,
            },
        )

    if report_id:
        upload_rec = db.query(ReportUpload).filter(ReportUpload.report_id == uuid.UUID(report_id)).first()
        if upload_rec:
            upload_rec.status = "COMPLETED"
            upload_rec.case_id = case.case_id

    db.commit()
    return {"case_id": str(case.case_id), "review_status": case.review_status}


# --- 3. MANUAL ENTRY + DUPLICATE RECONCILIATION ---
@app.post("/api/v1/events/manual")
def add_manual_event(data: ManualEventCreate, db: Session = Depends(get_db)):
    case = db.query(PetCase).filter(PetCase.case_id == data.case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    return reconcile_or_insert_event(
        db=db,
        case_id=data.case_id,
        parent_event_id=data.parent_event_id,
        event_type=data.event_type,
        name=data.name,
        source="MANUAL",
        details=data.details,
    )


# --- 4. HITL REVIEW QUEUE & ANONYMIZED KB PROMOTION ---
@app.get("/api/v1/review-queue")
def review_queue(db: Session = Depends(get_db)):
    return db.query(PetCase).filter(PetCase.review_status == "NEEDS_REVIEW").all()


@app.post("/api/v1/cases/{case_id}/approve")
def approve_case(case_id: str, outcome: str = "RESOLVED", db: Session = Depends(get_db)):
    case = db.query(PetCase).filter(PetCase.case_id == uuid.UUID(case_id)).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    case.review_status = "VERIFIED"
    case.status = outcome

    # Strip pet name & microchip ID before writing to AnonymizedPetCase
    kb = AnonymizedPetCase(
        source_case_id=case.case_id,
        species=case.pet.species,
        breed=case.pet.breed,
        age_months=case.age_at_visit_months,
        complaints=[e.name for e in case.events if e.event_type == "COMPLAINT"],
        diagnoses=[e.name for e in case.events if e.event_type == "DIAGNOSIS"],
        tests=[
            {"name": e.name, "abnormal": (e.details or {}).get("flag") not in (None, "NORMAL")}
            for e in case.events
            if e.event_type in ("TEST_ORDERED", "TEST_RESULT")
        ],
        treatments=[
            {"name": e.name, "outcome": outcome}
            for e in case.events
            if e.event_type == "TREATMENT"
        ],
        outcome=outcome,
    )
    db.merge(kb)
    db.commit()
    return {"status": "VERIFIED_AND_ANONYMIZED", "case_id": case_id}


# --- 5. COHORT RECOMMENDATIONS ---
@app.get("/api/v1/recommendations/{category_id}")
def recommend(category_id: str, complaints: str = "", db: Session = Depends(get_db)):
    cat = db.query(BreedCategory).filter(BreedCategory.category_id == uuid.UUID(category_id)).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    return generate_cohort_recommendations(db, cat, complaints)
