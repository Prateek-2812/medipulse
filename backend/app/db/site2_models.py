"""
app/db/site2_models.py
----------------------
SQLAlchemy ORM models for Site 2 — Diagnosis & Medication Data.

Tables
------
diagnoses_medications          vertical fragment: all per-encounter clinical cols
replicated_admission_type_lookup   read-only replica from Site 1
replicated_patients                read-only replica of patient demographics
"""

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, Column, SmallInteger, String, TIMESTAMP
from sqlalchemy.orm import validates

from app.db.base import BaseSite2


# ─── Replicated: Admission Type Lookup ───────────────────────────────────────
class ReplicatedAdmissionTypeLookup(BaseSite2):
    __tablename__ = "replicated_admission_type_lookup"

    id             = Column(SmallInteger, primary_key=True)
    description    = Column(String(60), nullable=False)
    replicated_at  = Column(TIMESTAMP(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc))


# ─── Replicated: Patient Demographics ────────────────────────────────────────
class ReplicatedPatient(BaseSite2):
    __tablename__ = "replicated_patients"

    patient_nbr   = Column(BigInteger, primary_key=True)
    race          = Column(String(25))
    gender        = Column(String(10), nullable=False)
    age           = Column(String(10), nullable=False)
    replicated_at = Column(TIMESTAMP(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc))


# ─── Diagnoses & Medications ──────────────────────────────────────────────────
class DiagnosisMedication(BaseSite2):
    __tablename__ = "diagnoses_medications"

    encounter_id             = Column(BigInteger, primary_key=True)

    # Diagnoses
    diag_1                   = Column(String(10))
    diag_2                   = Column(String(10))
    diag_3                   = Column(String(10))
    number_diagnoses         = Column(SmallInteger, nullable=False)

    # Medications — 23 columns, values: 'No' | 'Steady' | 'Up' | 'Down'
    metformin                = Column(String(10))
    repaglinide              = Column(String(10))
    nateglinide              = Column(String(10))
    chlorpropamide           = Column(String(10))
    glimepiride              = Column(String(10))
    acetohexamide            = Column(String(10))
    glipizide                = Column(String(10))
    glyburide                = Column(String(10))
    tolbutamide              = Column(String(10))
    pioglitazone             = Column(String(10))
    rosiglitazone            = Column(String(10))
    acarbose                 = Column(String(10))
    miglitol                 = Column(String(10))
    troglitazone             = Column(String(10))
    tolazamide               = Column(String(10))
    examide                  = Column(String(10))
    citoglipton              = Column(String(10))
    insulin                  = Column(String(10))
    glyburide_metformin      = Column(String(10))   # CSV: glyburide-metformin
    glipizide_metformin      = Column(String(10))   # CSV: glipizide-metformin
    glimepiride_pioglitazone = Column(String(10))   # CSV: glimepiride-pioglitazone
    metformin_rosiglitazone  = Column(String(10))   # CSV: metformin-rosiglitazone
    metformin_pioglitazone   = Column(String(10))   # CSV: metformin-pioglitazone

    # Outcome flags
    change                   = Column(String(5), nullable=False)   # 'Ch' | 'No'
    diabetes_med             = Column(String(5), nullable=False)   # 'Yes' | 'No'


# ─── Medication column list (used in loader & query helpers) ──────────────────
MEDICATION_COLS = [
    "metformin", "repaglinide", "nateglinide", "chlorpropamide",
    "glimepiride", "acetohexamide", "glipizide", "glyburide",
    "tolbutamide", "pioglitazone", "rosiglitazone", "acarbose",
    "miglitol", "troglitazone", "tolazamide", "examide",
    "citoglipton", "insulin", "glyburide_metformin",
    "glipizide_metformin", "glimepiride_pioglitazone",
    "metformin_rosiglitazone", "metformin_pioglitazone",
]
