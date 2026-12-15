from typing import Optional, Tuple

# Standardized veterinary UCUM unit conversions
UNIT_CONVERSIONS = {
    ("creatinine", "umol/l"): ("mg/dL", 0.01131),
    ("creatinine", "µmol/l"): ("mg/dL", 0.01131),
    ("glucose", "mmol/l"): ("mg/dL", 18.0182),
    ("bun", "mmol/l"): ("mg/dL", 2.8011),
}

# Physiological guardrails to flag corrupted OCR readings
PHYSIOLOGICAL_BOUNDS = {
    ("CANINE", "creatinine"): (0.1, 25.0),
    ("FELINE", "creatinine"): (0.1, 25.0),
    ("CANINE", "glucose"): (15.0, 900.0),
    ("FELINE", "glucose"): (15.0, 900.0),
}


def normalize_unit(analyte: str, value: Optional[float], unit: Optional[str]) -> Tuple[Optional[float], Optional[str]]:
    if value is None or not unit:
        return value, unit
    key = (analyte.strip().lower(), unit.strip().lower())
    if key in UNIT_CONVERSIONS:
        target_unit, multiplier = UNIT_CONVERSIONS[key]
        return round(value * multiplier, 2), target_unit
    return value, unit


def is_physiologically_plausible(species: str, analyte: str, value: Optional[float]) -> bool:
    if value is None:
        return True
    bounds = PHYSIOLOGICAL_BOUNDS.get((species.upper(), analyte.strip().lower()))
    if not bounds:
        return True
    return bounds[0] <= value <= bounds[1]
