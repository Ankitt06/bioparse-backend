import os
import urllib.parse
from io import BytesIO
from typing import List, Optional, Literal
import boto3
import requests
from pypdf import PdfReader
from pydantic import BaseModel, Field
from langchain_google_genai import ChatGoogleGenerativeAI

s3 = boto3.client("s3")
sns = boto3.client("sns")


class Marker(BaseModel):
    test_name: str
    value: Optional[float] = None
    unit: Optional[str] = None
    reference_range: Optional[str] = None
    flag: Literal["NORMAL", "HIGH", "LOW", "CRITICAL"] = "NORMAL"
    confidence: float = Field(ge=0.0, le=1.0, default=0.95)


class VetExtraction(BaseModel):
    pet_name: str
    species: Literal["CANINE", "FELINE", "AVIAN", "EXOTIC"] = "CANINE"
    breed: str = "Mixed Breed"
    complaints: List[str] = Field(default_factory=list)
    diagnoses: List[str] = Field(default_factory=list)
    markers: List[Marker] = Field(default_factory=list)
    treatments: List[str] = Field(default_factory=list)


def handler(event, context):
    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0).with_structured_output(VetExtraction)

    for rec in event.get("Records", []):
        bucket = rec["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(rec["s3"]["object"]["key"])
        # Expected key format: uploads/{pet_id}/{report_id}_{filename}
        _, pet_id, fname = key.split("/", 2)
        report_id = fname.split("_", 1)[0]

        pdf_bytes = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
        reader = PdfReader(BytesIO(pdf_bytes))
        raw_text = "\n".join(page.extract_text() or "" for page in reader.pages)

        # pyrefly: ignore[bad-assignment]
        extracted: VetExtraction = llm.invoke(
            f"Extract veterinary diagnostic lab report values, complaints, diagnoses, and treatments. "
            f"Mark life-threatening biomarkers as CRITICAL and estimate extraction confidence (0.0 to 1.0):\n\n{raw_text[:12000]}"
        )

        critical_items = [m for m in extracted.markers if m.flag == "CRITICAL"]
        if critical_items:
            alert_lines = "\n".join(
                f"- {m.test_name}: {m.value} {m.unit or ''} (Ref: {m.reference_range or 'N/A'})"
                for m in critical_items
            )
            sns.publish(
                TopicArn=os.environ["SNS_TOPIC_ARN"],
                Subject=f"[BioParse Vet Alert] Critical Biomarkers for {extracted.pet_name}",
                Message=f"Critical lab values detected for pet {extracted.pet_name}:\n\n{alert_lines}",
            )

        requests.post(
            f"{os.environ['BACKEND_URL']}?pet_id={pet_id}&report_id={report_id}",
            json=extracted.model_dump(),
            timeout=15,
        )

    return {"status": "ok"}
