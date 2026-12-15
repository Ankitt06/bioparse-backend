from pydantic import BaseModel, Field
from typing import List, Optional, Literal, Dict, Any
from uuid import UUID


class LabMarker(BaseModel):
    test_name: str
    value: Optional[float] = None
    unit: Optional[str] = None
    reference_range: Optional[str] = None
    flag: Literal["NORMAL", "HIGH", "LOW", "CRITICAL"] = "NORMAL"
    confidence: float = Field(ge=0.0, le=1.0, default=0.95)


class VetReportExtraction(BaseModel):
    pet_name: str
    species: Literal["CANINE", "FELINE", "AVIAN", "EXOTIC"] = "CANINE"
    breed: str = "Mixed Breed"
    complaints: List[str] = Field(default_factory=list)
    diagnoses: List[str] = Field(default_factory=list)
    markers: List[LabMarker] = Field(default_factory=list)
    treatments: List[str] = Field(default_factory=list)


class PetCreate(BaseModel):
    name: str
    species: Literal["CANINE", "FELINE", "AVIAN", "EXOTIC"]
    breed: str
    age_months: int = Field(ge=0)
    sex: str
    microchip_id: Optional[str] = None
    extra_traits: Dict[str, Any] = Field(default_factory=dict)


class CategoryCreate(BaseModel):
    label: str
    species: Literal["CANINE", "FELINE", "AVIAN", "EXOTIC"]
    breed_filter: Optional[str] = None
    min_age_months: int = Field(ge=0, default=0)
    max_age_months: int = Field(ge=0, default=360)


class ManualEventCreate(BaseModel):
    case_id: UUID
    parent_event_id: Optional[UUID] = None
    event_type: Literal["COMPLAINT", "DIAGNOSIS", "TEST_ORDERED", "TEST_RESULT", "TREATMENT", "OUTCOME"]
    name: str
    details: Dict[str, Any] = Field(default_factory=dict)
