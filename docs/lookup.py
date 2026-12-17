#!/usr/bin/env python3
"""Vet lookup: python3 lookup.py "Labrador Retriever" 6   -> what to expect at age 6 (and upcoming).
Reads dog_annual_lifecycle.csv and breed_age_condition_risk.csv from the same folder. Educational only."""
import csv, sys, os
d = os.path.dirname(os.path.abspath(__file__))
name, age = sys.argv[1].lower(), sys.argv[2]
L = [r for r in csv.DictReader(open(os.path.join(d,'dog_annual_lifecycle.csv'),encoding='utf-8-sig')) if name in r['breed_name'].lower() and r['age_years']==age]
if not L: sys.exit('No match (check breed name / age within lifespan).')
for r in L:
    print(f"== {r['breed_name']} | age {r['age_label']} | {r['life_stage']} | avg lifespan {r['avg_lifespan_years']} y ({r['lifespan_range_source']})")
    for k in ['breed_risks_in_onset_window_now','breed_risks_ongoing_monitoring','breed_risks_upcoming_within_24mo','breed_risks_later_in_life','lifelong_genetic_or_drug_flags','typical_clinical_symptoms','diagnostic_recommendations','preventive_measures','recommended_vet_examinations','monitoring_requirements']:
        print(f"- {k}: {r[k]}")
    print('!', r['safety_notice'])
