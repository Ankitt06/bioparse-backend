import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Integer, Float, ForeignKey, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .database import Base


class Pet(Base):
    __tablename__ = "pets"

    pet_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    species = Column(String(32), nullable=False, index=True)  # CANINE | FELINE | AVIAN | EXOTIC
    breed = Column(String(100), nullable=False, index=True)
    age_months = Column(Integer, nullable=False)
    sex = Column(String(20), nullable=False)
    microchip_id = Column(String(64), nullable=True, unique=True)
    extra_traits = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)

    cases = relationship("PetCase", back_populates="pet")


class ReportUpload(Base):
    __tablename__ = "report_uploads"

    report_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pet_id = Column(UUID(as_uuid=True), ForeignKey("pets.pet_id"), nullable=False)
    filename = Column(String(255), nullable=False)
    s3_key = Column(String(512), nullable=False)
    status = Column(String(24), default="PROCESSING")  # PROCESSING | COMPLETED | FAILED
    case_id = Column(UUID(as_uuid=True), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class BreedCategory(Base):
    __tablename__ = "breed_categories"

    category_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    label = Column(String(128), nullable=False, unique=True)
    species = Column(String(32), nullable=False, index=True)
    breed_filter = Column(String(100), nullable=True)
    min_age_months = Column(Integer, default=0)
    max_age_months = Column(Integer, default=360)


class PetCase(Base):
    __tablename__ = "pet_cases"

    case_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pet_id = Column(UUID(as_uuid=True), ForeignKey("pets.pet_id"), nullable=False)
    age_at_visit_months = Column(Integer, nullable=False)
    status = Column(String(24), default="ACTIVE")          # ACTIVE | RESOLVED | CHRONIC
    review_status = Column(String(24), default="VERIFIED") # NEEDS_REVIEW | VERIFIED
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    pet = relationship("Pet", back_populates="cases")
    events = relationship("CaseEvent", back_populates="pet_case", cascade="all, delete-orphan")


class CaseEvent(Base):
    __tablename__ = "case_events"

    event_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id = Column(UUID(as_uuid=True), ForeignKey("pet_cases.case_id"), nullable=False)
    parent_event_id = Column(UUID(as_uuid=True), ForeignKey("case_events.event_id"), nullable=True)
    event_type = Column(String(24), nullable=False)  # COMPLAINT | DIAGNOSIS | TEST_ORDERED | TEST_RESULT | TREATMENT | OUTCOME
    name = Column(String(200), nullable=False)
    confidence = Column(Float, default=1.0)
    source = Column(String(24), default="MANUAL")      # PDF_EXTRACT | MANUAL
    details = Column(JSON, default=dict)
    recorded_at = Column(DateTime, default=datetime.utcnow)

    pet_case = relationship("PetCase", back_populates="events")


class AnonymizedPetCase(Base):
    """De-identified veterinary case repository used for cross-patient cohort patterns."""
    __tablename__ = "anonymized_pet_cases"

    kb_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_case_id = Column(UUID(as_uuid=True), unique=True, nullable=False)
    species = Column(String(32), nullable=False, index=True)
    breed = Column(String(100), nullable=False, index=True)
    age_months = Column(Integer, nullable=False)
    complaints = Column(JSON, default=list)
    diagnoses = Column(JSON, default=list)
    tests = Column(JSON, default=list)
    treatments = Column(JSON, default=list)
    outcome = Column(String(24), nullable=False)
    recorded_at = Column(DateTime, default=datetime.utcnow)
