"""
app/db/queries.py
-----------------
Distributed query helpers.

Because the three sites are separate PostgreSQL instances, cross-site
JOINs cannot be expressed as a single SQL statement.  Instead, we
fetch from each site independently and merge the results in Python.

All public functions are async and accept SQLAlchemy AsyncSession objects
for each site.  They return plain dicts so routers can serialize them
directly with FastAPI's jsonable_encoder.
"""

import re
from typing import Any, Optional

from sqlalchemy import select, text, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.site1_models import (
    Patient,
    AdmissionEmergency, AdmissionUrgent,
    AdmissionElective, AdmissionOther,
)
from app.db.site2_models import DiagnosisMedication
from app.db.site3_models import LabClinicalPart1, LabClinicalPart2, LabClinicalPart3


# ─── Helpers ──────────────────────────────────────────────────────────────────
def _row_to_dict(row) -> dict:
    """Convert an ORM model instance to a plain dict."""
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


async def _get_admission_by_encounter(
    db1: AsyncSession, encounter_id: int
) -> Optional[dict]:
    """
    Fetch the admission row for encounter_id from whichever Site-1 fragment
    holds it.  Returns None if not found.
    """
    for FragmentCls in (
        AdmissionEmergency, AdmissionUrgent,
        AdmissionElective, AdmissionOther,
    ):
        result = await db1.get(FragmentCls, encounter_id)
        if result is not None:
            return _row_to_dict(result)
    return None


async def _get_lab_by_encounter(
    db3: AsyncSession, encounter_id: int
) -> Optional[dict]:
    """
    Fetch lab/clinical data from whichever Site-3 fragment holds the row.
    """
    for FragmentCls in (LabClinicalPart1, LabClinicalPart2, LabClinicalPart3):
        result = await db3.get(FragmentCls, encounter_id)
        if result is not None:
            return _row_to_dict(result)
    return None


# ─── Public API ───────────────────────────────────────────────────────────────

async def get_full_encounter(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
    encounter_id: int,
) -> Optional[dict]:
    """
    Distributed join: fetch all data for a single encounter across all 3 sites.

    Simulates a distributed query:
        Site1.admissions JOIN Site2.diagnoses_medications JOIN Site3.lab_clinical
        ON encounter_id

    Returns a merged dict, or None if the encounter is not found.
    """
    # ── Site 1: admission + patient ──────────────────────────────────────────
    adm = await _get_admission_by_encounter(db1, encounter_id)
    if adm is None:
        return None

    patient = await db1.get(Patient, adm["patient_nbr"])
    patient_dict = _row_to_dict(patient) if patient else {}

    # ── Site 2: diagnoses & medications ──────────────────────────────────────
    diagmed = await db2.get(DiagnosisMedication, encounter_id)
    diagmed_dict = _row_to_dict(diagmed) if diagmed else {}

    # ── Site 3: lab & clinical ────────────────────────────────────────────────
    lab = await _get_lab_by_encounter(db3, encounter_id)
    lab_dict = lab or {}

    # ── Merge (encounter_id is the join key) ──────────────────────────────────
    merged = {
        "encounter_id": encounter_id,
        "patient":      patient_dict,
        "admission":    {k: v for k, v in adm.items() if k != "patient_nbr"},
        "diagnosis":    diagmed_dict,
        "lab":          lab_dict,
    }
    return merged


async def get_site_stats(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
) -> dict:
    """
    Return row counts per table/fragment across all sites.
    Useful for the DB-Monitoring dashboard page.
    """
    async def count(db: AsyncSession, table_name: str) -> int:
        if not re.match(r"^[a-zA-Z0-9_]+$", table_name):
            raise ValueError(f"Invalid table identifier: {table_name}")
        result = await db.execute(
            text(f"SELECT COUNT(*) FROM {table_name}")
        )
        return result.scalar() or 0

    return {
        "site1": {
            "patients":             await count(db1, "patients"),
            "admissions_emergency": await count(db1, "admissions_emergency"),
            "admissions_urgent":    await count(db1, "admissions_urgent"),
            "admissions_elective":  await count(db1, "admissions_elective"),
            "admissions_other":     await count(db1, "admissions_other"),
        },
        "site2": {
            "diagnoses_medications":         await count(db2, "diagnoses_medications"),
            "replicated_patients":           await count(db2, "replicated_patients"),
            "replicated_admission_type_lookup": await count(db2, "replicated_admission_type_lookup"),
        },
        "site3": {
            "lab_clinical_part1": await count(db3, "lab_clinical_part1"),
            "lab_clinical_part2": await count(db3, "lab_clinical_part2"),
            "lab_clinical_part3": await count(db3, "lab_clinical_part3"),
            "replicated_admission_type_lookup": await count(db3, "replicated_admission_type_lookup"),
        },
    }


async def search_patients_by_age(
    db1: AsyncSession,
    db3: AsyncSession,
    age_bracket: str,
) -> list[dict]:
    """
    Distributed query example:
      1. Fetch patient_nbrs from Site 1 filtered by age bracket.
      2. Fetch encounter readmission outcomes from Site 3 for those patients.

    Demonstrates a distributed semi-join pattern.
    """
    # Step 1 — Site 1: get patient_nbrs for the age group
    result = await db1.execute(
        select(Patient.patient_nbr).where(Patient.age == age_bracket)
    )
    patient_nbrs = [r[0] for r in result.fetchall()]
    if not patient_nbrs:
        return []

    # Step 2 — Site 1: get encounter_ids for those patients (all fragments)
    encounter_ids: list[int] = []
    for FragCls in (AdmissionEmergency, AdmissionUrgent, AdmissionElective, AdmissionOther):
        res = await db1.execute(
            select(FragCls.encounter_id).where(FragCls.patient_nbr.in_(patient_nbrs))
        )
        encounter_ids.extend(r[0] for r in res.fetchall())

    if not encounter_ids:
        return []

    # Step 3 — Site 3: get readmission outcomes (scan all three fragments)
    rows: list[dict] = []
    for FragCls in (LabClinicalPart1, LabClinicalPart2, LabClinicalPart3):
        res = await db3.execute(
            select(
                FragCls.encounter_id,
                FragCls.readmitted,
                FragCls.readmitted_30_days,
                FragCls.num_lab_procedures,
                FragCls.a1c_result,
            ).where(FragCls.encounter_id.in_(encounter_ids))
        )
        for row in res.fetchall():
            rows.append(dict(row._mapping))

    return rows
