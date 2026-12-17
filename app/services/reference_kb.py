import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

DOCS_DIR = Path(__file__).resolve().parent.parent.parent / "docs"


def _load_json(filename: str) -> Any:
    path = DOCS_DIR / filename
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _get_kb() -> Dict[str, Any]:
    profiles_raw = _load_json("breed_health_profiles.json") or []
    symptoms_raw = _load_json("symptoms_diagnostics.json") or {}
    treatments_raw = _load_json("treatment_protocols.json") or {}
    emergencies_raw = _load_json("emergency_conditions.json") or {}
    preventive_raw = _load_json("preventive_care.json") or {}
    refs_raw = _load_json("clinical_references.json") or {}

    profiles_by_breed = {
        (p.get("breed_name") or "").strip().lower(): p for p in profiles_raw
    }
    cond_tests = {
        c["condition_id"]: c
        for c in symptoms_raw.get("condition_to_diagnostic_tests", [])
        if "condition_id" in c
    }
    cond_treatments = {
        t["condition_id"]: t
        for t in treatments_raw.get("treatments", [])
        if "condition_id" in t
    }
    refs_by_id = {
        r["reference_id"]: r
        for r in refs_raw.get("references", [])
        if "reference_id" in r
    }

    return {
        "profiles_by_breed": profiles_by_breed,
        "symptom_map": symptoms_raw.get("symptom_to_possible_conditions", []),
        "cond_tests": cond_tests,
        "cond_treatments": cond_treatments,
        "emergencies": emergencies_raw.get("emergencies", []),
        "preventive": preventive_raw.get("items", []),
        "refs_by_id": refs_by_id,
    }


def _match_breed_profile(breed_filter: Optional[str], profiles_by_breed: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not breed_filter:
        return None
    key = breed_filter.strip().lower()
    if key in profiles_by_breed:
        return profiles_by_breed[key]
    for b_key, profile in profiles_by_breed.items():
        if key in b_key or b_key in key:
            return profile
    return None


def _life_stage_tags(min_age_months: int, max_age_months: int) -> set[str]:
    tags = {"all", "adult"}
    if min_age_months <= 12:
        tags.add("puppy")
    if max_age_months >= 84:
        tags.add("senior")
    return tags


def get_reference_decision_support(
    species: str,
    breed_filter: Optional[str],
    min_age_months: int,
    max_age_months: int,
    complaints_query: str = "",
) -> Dict[str, Any]:
    """Return educational/reference decision-support data from docs/ JSON knowledge base."""
    if species.upper() != "CANINE":
        return {
            "available": False,
            "note": f"Reference breed/symptom knowledge base currently covers CANINE breeds only (requested {species}).",
            "emergency_flags": [],
            "breed_predispositions": [],
            "suggested_diagnostics": [],
            "management_considerations": [],
            "preventive_care": [],
            "references": [],
        }

    kb = _get_kb()
    query_terms = [q.strip().lower() for q in complaints_query.split(",") if q.strip()]

    # 1. Breed Health Profile & Onset-Window Predispositions
    profile = _match_breed_profile(breed_filter, kb["profiles_by_breed"])
    breed_predispositions: List[Dict[str, Any]] = []
    if profile:
        for cond in profile.get("conditions", []):
            window = cond.get("onset_window_months")
            in_window = True
            if isinstance(window, list) and len(window) == 2:
                in_window = not (window[1] < min_age_months or window[0] > max_age_months)
            if in_window:
                breed_predispositions.append(
                    {
                        "condition_id": cond.get("condition_id"),
                        "condition_name": cond.get("condition_name"),
                        "category": cond.get("category"),
                        "evidence_level": cond.get("evidence_level_breed_link", "L2"),
                        "screening": cond.get("screening"),
                    }
                )

    # 2. Emergency Triage Flags
    emergency_flags: List[Dict[str, Any]] = []
    if query_terms:
        for em in kb["emergencies"]:
            signs = [s.lower() for s in em.get("emergency_signs", [])]
            matched_signs = [
                s for s in signs if any(term in s or s in term for term in query_terms)
            ]
            if matched_signs:
                emergency_flags.append(
                    {
                        "emergency_id": em.get("emergency_id"),
                        "name": em.get("name"),
                        "urgency_level": em.get("urgency_level"),
                        "matched_signs": matched_signs[:4],
                        "immediate_action": em.get("immediate_action") or em.get("triage_note"),
                    }
                )

    # 3. Symptom -> Candidate Conditions -> Diagnostics & Management Categories
    matched_condition_ids: List[str] = []
    if query_terms:
        for entry in kb["symptom_map"]:
            sym = (entry.get("symptom") or "").lower()
            if any(term in sym or sym in term for term in query_terms):
                for cid in entry.get("possible_conditions", []):
                    if cid not in matched_condition_ids:
                        matched_condition_ids.append(cid)

    # Fall back to breed predispositions if no symptom terms matched
    if not matched_condition_ids and breed_predispositions:
        matched_condition_ids = [
            p["condition_id"] for p in breed_predispositions if p.get("condition_id")
        ][:5]

    suggested_diagnostics: List[Dict[str, Any]] = []
    management_considerations: List[Dict[str, Any]] = []
    ref_ids_used: set[str] = {"REF-USER-PDF"}

    for cid in matched_condition_ids[:5]:
        diag = kb["cond_tests"].get(cid)
        if diag:
            suggested_diagnostics.append(
                {
                    "condition_id": cid,
                    "condition_name": diag.get("condition_name"),
                    "tests": diag.get("diagnostic_tests", [])[:6],
                    "detail_level": diag.get("detail_level"),
                }
            )
        tx = kb["cond_treatments"].get(cid)
        if tx:
            management_considerations.append(
                {
                    "condition_id": cid,
                    "condition_name": tx.get("condition_name"),
                    "options": (
                        tx.get("standard_management_options")
                        or tx.get("medical_treatment_categories")
                        or []
                    )[:4],
                    "cautions": tx.get("cautions", [])[:2],
                }
            )

    # 4. Preventive Care for Life Stage
    stage_tags = _life_stage_tags(min_age_months, max_age_months)
    preventive_care: List[Dict[str, Any]] = []
    for item in kb["preventive"]:
        applies = (item.get("applies_to") or "all").lower()
        if applies in stage_tags or any(t in applies for t in stage_tags):
            preventive_care.append(
                {
                    "care_id": item.get("care_id"),
                    "topic": item.get("topic"),
                    "recommendation": item.get("recommendation"),
                    "region": item.get("region", "global"),
                }
            )
            for rid in item.get("reference_ids", []):
                ref_ids_used.add(rid)
        if len(preventive_care) >= 4:
            break

    references = [
        {
            "reference_id": rid,
            "citation": kb["refs_by_id"][rid].get("citation"),
            "verification_status": kb["refs_by_id"][rid].get("verification_status"),
        }
        for rid in sorted(ref_ids_used)
        if rid in kb["refs_by_id"]
    ]

    return {
        "available": True,
        "disclaimer": (
            "REFERENCE DECISION SUPPORT ONLY (L2-L4 educational knowledge base; "
            "not a definitive diagnosis or dosing protocol)."
        ),
        "breed_matched": profile.get("breed_name") if profile else None,
        "emergency_flags": emergency_flags[:3],
        "breed_predispositions": breed_predispositions[:6],
        "suggested_diagnostics": suggested_diagnostics,
        "management_considerations": management_considerations,
        "preventive_care": preventive_care,
        "references": references,
    }
