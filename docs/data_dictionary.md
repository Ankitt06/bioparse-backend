# Canine Health Knowledge Base - Data Dictionary

Generated from the user-supplied PDF *Veterinary Canine Breed Reference Manual* (154 breeds, 8 groups incl. "Native Indian").
**Educational/decision-support data only. Not a diagnosis, prescription or validated clinical protocol. No medication doses are included.**

## Scope and honest limits
- **154 breeds**, not 422: no verifiable WDF 422-breed catalogue was found; the supplied PDF is the only breed source. A WDF/FCI list can be merged later via `registry_id`.
- Fields absent from the PDF (country of origin, height, sex-specific weights, registry ID, body/skull/coat) are **null**, not invented.
- Breed -> condition links come from the PDF's "predispositions" column (evidence **L2**, unverified). Conditions are normalised into 168 catalogue entries.
- **Onset windows are L4 estimates** (general veterinary knowledge), *not* breed-specific prevalence and *not* probabilities. 30 conditions have no established onset window and are flagged instead of dated.
- Only 59 of 168 conditions have curated condition-specific clinical detail (`detail_level = curated_condition_specific`); the rest use specialty-level templates (`specialty_template`).
- Only the user PDF was opened. Other references are named guidelines/registries (`verification_status = named_not_opened`) and must be verified before being cited as evidence. Level L1 (confirmed in primary sources) is therefore assigned to nothing yet.

## Evidence levels
| Code | Meaning |
|---|---|
| L1 | Confirmed in peer-reviewed/primary/registry data (none assigned in this build) |
| L2 | Documented breed predisposition listed in the supplied PDF (secondary, unverified) |
| L3 | General age-related / life-stage guidance informed by named guidelines (not opened) |
| L4 | Estimate (general knowledge, e.g. onset window) |
| L5 | Unknown / not available |

## Keys (PostgreSQL-ready)
`breed_id` (BRD-0001..) -> `breeds_master`; `condition_id` (CND-001..) -> `medical_conditions`; `lifecycle_id` (LCY-#####); `risk_id` (RSK-######); `reference_id` (REF-*); `emergency_id` (EM-*); `care_id` (PC-###); `general_id` (GEN-*).
Foreign keys: lifecycle.breed_id, risk.breed_id, risk.condition_id, breed_health_profiles[].conditions[].condition_id, medical_conditions.affected_breeds[].breed_id, emergencies.linked_condition_ids, *.reference_ids.

## Files
1. **breeds_master.csv / .json** - one row per breed. Weight/lifespan parsed from the PDF; `lifespan_avg_years` = midpoint of source range; `lifespan_avg_rounded` = half-up integer; `size_class_derived` from weight midpoint (<=12 kg small, <=25 medium, <=40 large, >40 giant; used only for stage timing); `multi_variety_flag` = one row covers several size varieties (e.g. Poodle); `qa_flags` e.g. `wide_lifespan_range_verify`.
2. **breed_health_profiles.json** - per breed: mapped conditions (with onset windows, screening notes), drug/anaesthesia alerts from the PDF, QA flags and data gaps.
3. **dog_annual_lifecycle.csv** - one record per breed per whole-number age from 0 through the *maximum* of the breed's lifespan range (`within_average_lifespan` = age <= rounded average). Age 0 = 0-11 months. Key columns:
   - `life_stage_code`: puppy / adolescent (large & giant only) / young_adult / mature_adult (>=30% of average lifespan) / senior (>=75%) / geriatric (at/above average). Computed at mid-year age; thresholds are a simplification of AAHA life-stage concepts.
   - `breed_risks_in_onset_window_now`, `breed_risks_ongoing_monitoring`, `breed_risks_upcoming_within_24mo`, `breed_risks_later_in_life`, `lifelong_genetic_or_drug_flags`, `conditions_age_of_onset_not_established` - the timing buckets below.
   - symptoms, diagnostics, management categories, preventive measures, exam schedule, monitoring, sex-specific considerations, evidence summary.
4. **breed_age_condition_risk.csv** - relational long table (one row per breed x age x condition x timing) for filtering/search.
   `timing` values: `in_onset_window` | `upcoming_24mo` | `later_life` (within breed's max lifespan) | `ongoing_monitoring` (persistent condition after window) | `lifelong_genetic_flag` | `age_of_onset_not_established`. Non-persistent conditions past their window and windows beyond expected lifespan are omitted.
5. **medical_conditions.json** - condition catalogue + 14 general age-related conditions (`general_age_related_conditions`).
6. **symptoms_diagnostics.json** - symptom -> possible conditions; condition -> tests; findings -> possible treatment categories; emergency signs -> urgency. Possibilities only.
7. **treatment_protocols.json** - management *categories* per condition (medical, surgical, rehab, nutrition, cautions). `dosing_policy` states no doses.
8. **preventive_care.json** - vaccination, rabies, deworming, ectoparasites, heartworm, dental, nutrition, BCS/MCS, exercise, reproduction, senior screening, palliative care, with `region` (global / India). India items are flagged L4 and need verification against current official guidance.
9. **emergency_conditions.json** - 16 emergency/urgent entries with urgency tier, signs, linked conditions and breeds with a listed predisposition.
10. **clinical_references.json** - reference registry with `verification_status`.
11. **lookup.py** - `python3 lookup.py "Boxer" 5` prints that breed's record for the age.

## Using the files for vet search
Search by breed (+ age, size_class_derived, weight range) -> `dog_annual_lifecycle.csv` / `breed_age_condition_risk.csv`. Sex is handled as a general considerations column (intact vs neutered); breed-specific sex differences are not in the source and are not asserted.
