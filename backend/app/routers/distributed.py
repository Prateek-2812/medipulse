"""
app/routers/distributed.py
---------------------------
FastAPI routes exposing distributed query execution, 2PC transactions,
consistency audits, replica sync checks, and query monitoring.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_site1_db, get_site2_db, get_site3_db
from app.core.deps import require_admin, require_healthcare_user
from app.db.site1_models import User
from app.services import distributed as dist_svc

router = APIRouter(prefix="/distributed", tags=["Distributed DBMS"])


# ─── Request Schemas ──────────────────────────────────────────────────────────

class CreateEncounterRequest(BaseModel):
    encounter_id: int
    patient_nbr: int
    race: Optional[str] = "Caucasian"
    gender: Optional[str] = "Female"
    age: Optional[str] = "[50-60)"
    admission_type_id: int = 1
    discharge_disposition_id: Optional[int] = 1
    admission_source_id: Optional[int] = 7
    time_in_hospital: int = 3
    number_outpatient: Optional[int] = 0
    number_emergency: Optional[int] = 0
    number_inpatient: Optional[int] = 0
    diag_1: Optional[str] = "250.01"
    diag_2: Optional[str] = None
    diag_3: Optional[str] = None
    number_diagnoses: int = 1
    change: Optional[str] = "No"
    diabetes_med: Optional[str] = "No"
    medications: Optional[Dict[str, str]] = Field(default_factory=dict)
    num_lab_procedures: Optional[int] = 30
    num_procedures: Optional[int] = 0
    num_medications: Optional[int] = 10
    max_glu_serum: Optional[str] = "None"
    a1c_result: Optional[str] = "None"
    readmitted: Optional[str] = "NO"
    readmitted_30_days: Optional[bool] = None
    simulate_failure_at_site: Optional[str] = None


class UpdateEncounterRequest(BaseModel):
    data: Dict[str, Any]
    simulate_failure_at_site: Optional[str] = None


class SearchEncountersRequest(BaseModel):
    patient_nbr: Optional[int] = None
    race: Optional[str] = None
    gender: Optional[str] = None
    age_bracket: Optional[str] = None
    admission_type_id: Optional[int] = None
    min_time_in_hospital: Optional[int] = None
    max_time_in_hospital: Optional[int] = None
    diag_1: Optional[str] = None
    diag_2: Optional[str] = None
    diag_3: Optional[str] = None
    diabetes_med: Optional[str] = None
    change: Optional[str] = None
    insulin: Optional[str] = None
    metformin: Optional[str] = None
    readmitted: Optional[str] = None
    readmitted_30_days: Optional[bool] = None
    a1c_result: Optional[str] = None
    max_glu_serum: Optional[str] = None
    min_lab_procedures: Optional[int] = None
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/encounter/{encounter_id}", summary="Get unified encounter across all sites")
async def get_unified_encounter(
    encounter_id: int,
    current_user: User = Depends(require_healthcare_user),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """Distributed join reconstructing an encounter from Site 1, Site 2, and Site 3."""
    record = await dist_svc.get_unified_encounter(db1, db2, db3, encounter_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Encounter {encounter_id} not found across distributed sites",
        )
    return record


@router.post("/search", summary="Filtered distributed search across sites")
async def search_encounters(
    req: SearchEncountersRequest,
    current_user: User = Depends(require_healthcare_user),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """Execute multi-site filtered search with semi-join reduction."""
    filters = req.model_dump(exclude={"limit", "offset"}, exclude_none=True)
    return await dist_svc.search_distributed_encounters(
        db1, db2, db3, limit=req.limit, offset=req.offset, **filters
    )


@router.post("/transaction/create", summary="Atomic 2PC encounter creation across 3 sites")
async def create_encounter_transaction(
    req: CreateEncounterRequest,
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """
    Two-Phase Commit transaction that atomically writes across all three sites.
    Supports failure simulation at any site to verify rollback.
    """
    data = req.model_dump(exclude={"simulate_failure_at_site"}, exclude_none=True)
    result = await dist_svc.create_encounter_2pc(
        db1, db2, db3, data, simulate_failure_at_site=req.simulate_failure_at_site
    )
    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.to_dict(),
        )
    return result.to_dict()


@router.put("/transaction/update/{encounter_id}", summary="Atomic 2PC encounter update")
async def update_encounter_transaction(
    encounter_id: int,
    req: UpdateEncounterRequest,
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """Two-Phase Commit atomic update across sites."""
    result = await dist_svc.update_encounter_2pc(
        db1, db2, db3, encounter_id, req.data, simulate_failure_at_site=req.simulate_failure_at_site
    )
    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.to_dict(),
        )
    return result.to_dict()


@router.get("/consistency/record-counts", summary="Compare record counts across sites & fragments")
async def consistency_record_counts(
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    return await dist_svc.check_record_counts(db1, db2, db3)


@router.get("/consistency/presence", summary="Check encounter ID presence across sites")
async def consistency_encounter_presence(
    sample_limit: Optional[int] = Query(default=None, ge=1),
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    return await dist_svc.check_encounter_presence(db1, db2, db3, sample_limit=sample_limit)


@router.get("/consistency/encounter/{encounter_id}", summary="Check single encounter consistency")
async def consistency_single_encounter(
    encounter_id: int,
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    return await dist_svc.check_single_encounter_presence(db1, db2, db3, encounter_id)


@router.get("/consistency/audit", summary="Full distributed consistency health audit")
async def full_consistency_audit(
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    return await dist_svc.run_full_consistency_audit(db1, db2, db3)


@router.get("/replica-sync", summary="Audit replicated table synchronization status")
async def replica_sync_check(
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    return await dist_svc.check_replica_sync(db1, db2, db3)


@router.get("/logs", summary="Get distributed query execution logs")
async def get_query_logs(
    limit: int = Query(default=100, ge=1, le=1000),
    site: Optional[str] = Query(default=None),
    operation: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    current_admin: User = Depends(require_admin),
):
    return await dist_svc.get_query_logs(limit=limit, site=site, operation=operation, status=status)


@router.delete("/logs", summary="Clear distributed query execution logs")
async def clear_query_logs(current_admin: User = Depends(require_admin)):
    cleared = await dist_svc.clear_query_logs()
    return {"status": "cleared", "entries_removed": cleared}


@router.get("/metrics", summary="Get distributed query performance metrics")
async def get_query_metrics(current_admin: User = Depends(require_admin)):
    return await dist_svc.get_query_metrics()

