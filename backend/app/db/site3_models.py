"""
app/db/site3_models.py
----------------------
SQLAlchemy ORM models for Site 3 — Laboratory & Clinical Data.

Tables
------
lab_clinical          logical table (schema ref, kept empty in practice)
lab_clinical_part1    H-fragment: encounter_id < 200000
lab_clinical_part2    H-fragment: 200000 <= encounter_id < 350000
lab_clinical_part3    H-fragment: encounter_id >= 350000
replicated_admission_type_lookup  read-only replica from Site 1
"""

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Column, SmallInteger, String, TIMESTAMP

from app.db.base import BaseSite3


# ─── Replicated: Admission Type Lookup ───────────────────────────────────────
class ReplicatedAdmissionTypeLookup(BaseSite3):
    __tablename__ = "replicated_admission_type_lookup"

    id             = Column(SmallInteger, primary_key=True)
    description    = Column(String(60), nullable=False)
    replicated_at  = Column(TIMESTAMP(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc))


# ─── Shared column mixin for lab/clinical fragments ──────────────────────────
class _LabClinicalMixin:
    encounter_id        = Column(BigInteger, primary_key=True)
    num_lab_procedures  = Column(SmallInteger, nullable=False)
    num_procedures      = Column(SmallInteger, nullable=False)
    num_medications     = Column(SmallInteger, nullable=False)
    max_glu_serum       = Column(String(10))   # 'None'|'Norm'|'>200'|'>300'
    a1c_result          = Column(String(10))   # 'None'|'Norm'|'>7'|'>8'
    readmitted          = Column(String(5), nullable=False)   # '<30'|'>30'|'NO'
    readmitted_30_days  = Column(Boolean, nullable=False)     # derived bool


# ─── Logical Lab Clinical (schema reference) ──────────────────────────────────
class LabClinical(_LabClinicalMixin, BaseSite3):
    __tablename__ = "lab_clinical"


# ─── Fragment 1: encounter_id < 200000 ───────────────────────────────────────
class LabClinicalPart1(_LabClinicalMixin, BaseSite3):
    __tablename__ = "lab_clinical_part1"
    __table_args__ = (
        CheckConstraint("encounter_id < 200000", name="chk_lc1_range"),
    )


# ─── Fragment 2: 200000 <= encounter_id < 350000 ─────────────────────────────
class LabClinicalPart2(_LabClinicalMixin, BaseSite3):
    __tablename__ = "lab_clinical_part2"
    __table_args__ = (
        CheckConstraint(
            "encounter_id >= 200000 AND encounter_id < 350000",
            name="chk_lc2_range",
        ),
    )


# ─── Fragment 3: encounter_id >= 350000 ──────────────────────────────────────
class LabClinicalPart3(_LabClinicalMixin, BaseSite3):
    __tablename__ = "lab_clinical_part3"
    __table_args__ = (
        CheckConstraint("encounter_id >= 350000", name="chk_lc3_range"),
    )


# ─── Fragment routing helpers ─────────────────────────────────────────────────
def lab_fragment_class(encounter_id: int):
    """Return the correct fragment ORM class for a given encounter_id."""
    if encounter_id < 200_000:
        return LabClinicalPart1
    if encounter_id < 350_000:
        return LabClinicalPart2
    return LabClinicalPart3


def lab_fragment_for_range(encounter_id: int) -> int:
    """Return the part number (1/2/3) for the given encounter_id."""
    if encounter_id < 200_000:
        return 1
    if encounter_id < 350_000:
        return 2
    return 3
