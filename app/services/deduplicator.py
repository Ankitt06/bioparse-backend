from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from ..models import CaseEvent


def reconcile_or_insert_event(
    db: Session,
    case_id,
    event_type: str,
    name: str,
    source: str,
    details: dict,
    confidence: float = 1.0,
    parent_event_id=None,
) -> dict:
    cutoff = datetime.utcnow() - timedelta(hours=48)

    existing = (
        db.query(CaseEvent)
        .filter(
            CaseEvent.case_id == case_id,
            CaseEvent.event_type == event_type,
            CaseEvent.name.ilike(name.strip()),
            CaseEvent.recorded_at >= cutoff,
        )
        .first()
    )

    if not existing:
        event = CaseEvent(
            case_id=case_id,
            parent_event_id=parent_event_id,
            event_type=event_type,
            name=name.strip(),
            confidence=confidence,
            source=source,
            details=details,
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return {"action": "CREATED", "event_id": str(event.event_id)}

    # Detect conflicting numeric lab values vs enrichment
    old_val = existing.details.get("value") if existing.details else None
    new_val = details.get("value") if details else None

    if old_val is not None and new_val is not None and abs(float(old_val) - float(new_val)) > 0.01:
        existing.details = {
            **(existing.details or {}),
            "conflict": {
                "existing_value": old_val,
                "incoming_value": new_val,
                "incoming_source": source,
            },
        }
        db.commit()
        return {"action": "CONFLICT_FLAGGED", "event_id": str(existing.event_id)}

    if source == "PDF_EXTRACT":
        existing.source = "PDF_EXTRACT"
        existing.confidence = confidence

    existing.details = {**(existing.details or {}), **(details or {}), "reconciled": True}
    db.commit()
    return {"action": "MERGED_DUPLICATE", "event_id": str(existing.event_id)}
