"""
app/routers/patients.py
------------------------
Patient and encounter endpoints:
  - GET /patients: Filtered search across distributed sites with pagination.
  - GET /patients/{encounter_id}: Unified distributed encounter record.
Audits all accesses in the audit_logs table.
"""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_site1_db, get_site2_db, get_site3_db
from app.core.deps import require_healthcare_user
from app.db.site1_models import User
from app.services.audit import record_audit_log
from app.services.distributed import (
    get_unified_encounter,
    search_distributed_encounters,
)

router = APIRouter(prefix="/patients", tags=["Patients & Encounters"])


@router.get("", summary="Search patient encounters across distributed sites")
async def search_patients(
    encounter_id: Optional[int] = Query(default=None),
    patient_nbr: Optional[int] = Query(default=None),
    gender: Optional[str] = Query(default=None),
    race: Optional[str] = Query(default=None),
    age_bracket: Optional[str] = Query(default=None),
    admission_type_id: Optional[int] = Query(default=None),
    diag_1: Optional[str] = Query(default=None),
    readmitted: Optional[str] = Query(default=None),
    readmitted_30_days: Optional[bool] = Query(default=None),
    min_time_in_hospital: Optional[int] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_healthcare_user),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """
    Search encounters across Site 1, Site 2, and Site 3 using semi-join reduction.
    Requires 'healthcare_user' or 'admin' role.
    """
    # Record search in audit log
    await record_audit_log(
        db1=db1,
        username=current_user.username,
        action="SEARCH_PATIENTS",
        user_id=current_user.id,
        details=f"Filters: encounter_id={encounter_id}, patient_nbr={patient_nbr}, age={age_bracket}, gender={gender}, diag1={diag_1}, limit={limit}",
    )

    return await search_distributed_encounters(
        db1, db2, db3,
        encounter_id=encounter_id,
        patient_nbr=patient_nbr,
        gender=gender,
        race=race,
        age_bracket=age_bracket,
        admission_type_id=admission_type_id,
        diag_1=diag_1,
        readmitted=readmitted,
        readmitted_30_days=readmitted_30_days,
        min_time_in_hospital=min_time_in_hospital,
        limit=limit,
        offset=offset,
    )


@router.get("/{encounter_id}", summary="Get unified encounter record by encounter_id")
async def get_patient_encounter(
    encounter_id: int,
    current_user: User = Depends(require_healthcare_user),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """
    Reconstruct unified encounter record via distributed join across Site 1, Site 2, and Site 3.
    Records audit entry in audit_logs. Requires 'healthcare_user' or 'admin' role.
    """
    record = await get_unified_encounter(db1, db2, db3, encounter_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient encounter {encounter_id} not found across distributed sites",
        )

    patient_nbr = record.get("patient", {}).get("patient_nbr")

    # Record access in audit log
    await record_audit_log(
        db1=db1,
        username=current_user.username,
        action="VIEW_PATIENT",
        encounter_id=encounter_id,
        patient_nbr=patient_nbr,
        user_id=current_user.id,
        details=f"Retrieved unified encounter {encounter_id}",
    )

    return record
