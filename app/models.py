import uuid
from datetime import datetime
from typing import Any, Optional
from sqlalchemy import String, DateTime, Integer, Float, ForeignKey, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


class Pet(Base):
    __tablename__ = "pets"

    pet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    species: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # CANINE | FELINE | AVIAN | EXOTIC
    breed: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    age_months: Mapped[int] = mapped_column(Integer, nullable=False)
    sex: Mapped[str] = mapped_column(String(20), nullable=False)
    microchip_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True)
    extra_traits: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    cases: Mapped[list["PetCase"]] = relationship("PetCase", back_populates="pet")


class ReportUpload(Base):
    __tablename__ = "report_uploads"

    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("pets.pet_id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    s3_key: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PROCESSING")  # PROCESSING | COMPLETED | FAILED
    case_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class BreedCategory(Base):
    __tablename__ = "breed_categories"

    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    label: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    species: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    breed_filter: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    min_age_months: Mapped[int] = mapped_column(Integer, default=0)
    max_age_months: Mapped[int] = mapped_column(Integer, default=360)


class PetCase(Base):
    __tablename__ = "pet_cases"

    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("pets.pet_id"), nullable=False)
    age_at_visit_months: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE")          # ACTIVE | RESOLVED | CHRONIC
    review_status: Mapped[str] = mapped_column(String(24), default="VERIFIED") # NEEDS_REVIEW | VERIFIED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    pet: Mapped["Pet"] = relationship("Pet", back_populates="cases")
    events: Mapped[list["CaseEvent"]] = relationship("CaseEvent", back_populates="pet_case", cascade="all, delete-orphan")


class CaseEvent(Base):
    __tablename__ = "case_events"

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("pet_cases.case_id"), nullable=False)
    parent_event_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("case_events.event_id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)  # COMPLAINT | DIAGNOSIS | TEST_ORDERED | TEST_RESULT | TREATMENT | OUTCOME
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    source: Mapped[str] = mapped_column(String(24), default="MANUAL")      # PDF_EXTRACT | MANUAL
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    pet_case: Mapped["PetCase"] = relationship("PetCase", back_populates="events")


class AnonymizedPetCase(Base):
    """De-identified veterinary case repository used for cross-patient cohort patterns."""
    __tablename__ = "anonymized_pet_cases"

    kb_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True, nullable=False)
    species: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    breed: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    age_months: Mapped[int] = mapped_column(Integer, nullable=False)
    complaints: Mapped[list[Any]] = mapped_column(JSON, default=list)
    diagnoses: Mapped[list[Any]] = mapped_column(JSON, default=list)
    tests: Mapped[list[Any]] = mapped_column(JSON, default=list)
    treatments: Mapped[list[Any]] = mapped_column(JSON, default=list)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
