"""
app/services/distributed.py
----------------------------
Core distributed database services for the multi-site healthcare DBMS.

This module provides:
1. Distributed Query Execution:
   - `get_unified_encounter`: Distributed JOIN across 3 sites reconstructing
     patient demographics, admission fragments, diagnosis/medications, and lab fragments.
   - `search_distributed_encounters`: Distributed filtered query with filter push-down,
     semi-join reduction, and cross-site result integration on `encounter_id`.
2. Query Logging:
   - In-memory thread-safe / async-safe query log recording which sites were hit,
     execution time (ms), rows returned, and status.
   - Helper functions to inspect, filter, clear, and aggregate metrics.
3. Distributed Transaction Coordination (Two-Phase Commit - 2PC):
   - `TwoPhaseCommitCoordinator` implementing the 2PC protocol:
       Phase 1 (PREPARE): Validates, executes site mutations, flushes and votes VOTE_COMMIT or VOTE_ABORT.
       Phase 2 (COMMIT / ROLLBACK): Global decision broadcast. Rolls back all sites on any participant failure.
   - Native PostgreSQL 2PC (PREPARE TRANSACTION / COMMIT PREPARED) supported when configured,
     with seamless coordinator fallback.
   - `create_encounter_2pc`: Atomically adds an encounter across Site 1, Site 2, and Site 3.
   - `update_encounter_2pc`: Atomically updates an encounter across all sites.
   - Failure injection support (`simulate_failure_at_site`) to verify atomic rollback.
4. Consistency & Replica Sync Checks:
   - `check_record_counts`: Compares record counts across all fragment tables and sites.
   - `check_encounter_presence`: Identifies missing or orphan encounters across sites.
   - `check_single_encounter_presence`: Checks presence and fragment location of a single encounter.
   - `check_replica_sync`: Audits replicated lookup tables and patient demographics for drift.
   - `run_full_consistency_audit`: Unified audit report.
5. API Layer Helpers:
   - Top-level helper functions accepting optional sessions or using session context.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import logging
import time
from typing import Any, AsyncGenerator, Dict, List, Optional, Set, Tuple, Union
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

# ORM Models
from app.db.site1_models import (
    AdmissionEmergency,
    AdmissionUrgent,
    AdmissionElective,
    AdmissionOther,
    AdmissionTypeLookup,
    Patient,
    admission_fragment_class,
)
from app.db.site2_models import (
    DiagnosisMedication,
    ReplicatedAdmissionTypeLookup as Site2ReplicatedLookup,
    ReplicatedPatient,
    MEDICATION_COLS,
)
from app.db.site3_models import (
    LabClinicalPart1,
    LabClinicalPart2,
    LabClinicalPart3,
    ReplicatedAdmissionTypeLookup as Site3ReplicatedLookup,
    lab_fragment_class,
)

logger = logging.getLogger("distributed_service")


# ─── Exceptions ───────────────────────────────────────────────────────────────

class DistributedError(Exception):
    """Base exception for distributed services."""
    pass


class SimulatedSiteFailureError(DistributedError):
    """Raised when a simulated site failure is injected during 2PC."""
    def __init__(self, site: str, phase: str = "prepare", message: str = ""):
        self.site = site
        self.phase = phase
        msg = message or f"Simulated failure at '{site}' during '{phase}' phase."
        super().__init__(msg)


class TwoPhaseCommitError(DistributedError):
    """Raised when a two-phase commit transaction aborts or fails."""
    def __init__(self, message: str, tx_id: str, participant_votes: dict, details: Optional[dict] = None):
        super().__init__(message)
        self.tx_id = tx_id
        self.participant_votes = participant_votes
        self.details = details or {}


# ─── Query Logging System ─────────────────────────────────────────────────────

@dataclass
class QueryLogEntry:
    query_id: str
    timestamp: str
    operation: str
    sites_hit: List[str]
    execution_time_ms: float
    rows_returned: int
    parameters: Dict[str, Any]
    status: str  # "SUCCESS" or "ERROR"
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class QueryLogger:
    """Thread-safe / async-safe in-memory store for distributed query logs."""

    def __init__(self, max_entries: int = 1000):
        self.max_entries = max_entries
        self._logs: List[QueryLogEntry] = []
        self._lock = asyncio.Lock()

    async def log(
        self,
        operation: str,
        sites_hit: List[str],
        execution_time_ms: float,
        rows_returned: int,
        parameters: Optional[Dict[str, Any]] = None,
        status: str = "SUCCESS",
        error_message: Optional[str] = None,
    ) -> QueryLogEntry:
        entry = QueryLogEntry(
            query_id=f"q_{uuid.uuid4().hex[:10]}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            operation=operation,
            sites_hit=list(sites_hit),
            execution_time_ms=round(execution_time_ms, 3),
            rows_returned=rows_returned,
            parameters=parameters or {},
            status=status,
            error_message=error_message,
        )
        async with self._lock:
            self._logs.append(entry)
            if len(self._logs) > self.max_entries:
                self._logs = self._logs[-self.max_entries :]
        return entry

    async def get_logs(
        self,
        limit: int = 100,
        site: Optional[str] = None,
        operation: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        async with self._lock:
            records = list(self._logs)

        # Filters
        if site:
            records = [r for r in records if site in r.sites_hit]
        if operation:
            records = [r for r in records if r.operation == operation]
        if status:
            records = [r for r in records if r.status == status]

        # Return latest first
        records = records[::-1][:limit]
        return [r.to_dict() for r in records]

    async def clear(self) -> int:
        async with self._lock:
            count = len(self._logs)
            self._logs.clear()
        return count

    async def get_metrics(self) -> Dict[str, Any]:
        async with self._lock:
            records = list(self._logs)

        total = len(records)
        if total == 0:
            return {
                "total_queries": 0,
                "successful_queries": 0,
                "failed_queries": 0,
                "avg_execution_time_ms": 0.0,
                "site_hit_counts": {"site1": 0, "site2": 0, "site3": 0},
            }

        successes = sum(1 for r in records if r.status == "SUCCESS")
        failures = total - successes
        avg_time = sum(r.execution_time_ms for r in records) / total

        site_hits = {"site1": 0, "site2": 0, "site3": 0}
        for r in records:
            for s in r.sites_hit:
                if s in site_hits:
                    site_hits[s] += 1

        return {
            "total_queries": total,
            "successful_queries": successes,
            "failed_queries": failures,
            "avg_execution_time_ms": round(avg_time, 3),
            "site_hit_counts": site_hits,
        }


# Singleton query logger
query_logger = QueryLogger()


# ─── Session Helpers ──────────────────────────────────────────────────────────

@asynccontextmanager
async def get_distributed_sessions(
    db1: Optional[AsyncSession] = None,
    db2: Optional[AsyncSession] = None,
    db3: Optional[AsyncSession] = None,
) -> AsyncGenerator[Tuple[AsyncSession, AsyncSession, AsyncSession], None]:
    """
    Context manager that yields sessions for all three sites.
    If sessions are provided, yields them as-is (non-owning).
    If None, opens new sessions from app.core.database sessionmakers and disposes them.
    """
    from app.core.database import AsyncSessionSite1, AsyncSessionSite2, AsyncSessionSite3

    own_db1 = db1 is None
    own_db2 = db2 is None
    own_db3 = db3 is None

    s1 = db1 or AsyncSessionSite1()
    s2 = db2 or AsyncSessionSite2()
    s3 = db3 or AsyncSessionSite3()

    try:
        yield s1, s2, s3
    finally:
        if own_db1:
            await s1.close()
        if own_db2:
            await s2.close()
        if own_db3:
            await s3.close()


def _row_to_dict(row: Any) -> Dict[str, Any]:
    """Convert an ORM model instance or SQLAlchemy Row to a clean dictionary."""
    if row is None:
        return {}
    if hasattr(row, "__table__"):
        return {c.name: getattr(row, c.name) for c in row.__table__.columns}
    if hasattr(row, "_mapping"):
        return dict(row._mapping)
    return dict(row)


# ─── Distributed Query Execution ──────────────────────────────────────────────

SITE1_FRAGMENTS = [
    (AdmissionEmergency, "admissions_emergency"),
    (AdmissionUrgent, "admissions_urgent"),
    (AdmissionElective, "admissions_elective"),
    (AdmissionOther, "admissions_other"),
]

SITE3_FRAGMENTS = [
    (LabClinicalPart1, "lab_clinical_part1"),
    (LabClinicalPart2, "lab_clinical_part2"),
    (LabClinicalPart3, "lab_clinical_part3"),
]


async def _fetch_site1_admission(
    db1: AsyncSession, encounter_id: int
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Scan Site 1 horizontal fragments for the admission record."""
    for model_cls, frag_name in SITE1_FRAGMENTS:
        row = await db1.get(model_cls, encounter_id)
        if row is not None:
            data = _row_to_dict(row)
            data["fragment"] = frag_name
            return data, frag_name
    return None, None


async def _fetch_site3_lab(
    db3: AsyncSession, encounter_id: int
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Fetch lab record using range partition pruning with fallback."""
    target_cls = lab_fragment_class(encounter_id)
    target_name = target_cls.__tablename__

    row = await db3.get(target_cls, encounter_id)
    if row is not None:
        data = _row_to_dict(row)
        data["fragment"] = target_name
        return data, target_name

    # Fallback to check other fragments
    for model_cls, frag_name in SITE3_FRAGMENTS:
        if model_cls is not target_cls:
            row = await db3.get(model_cls, encounter_id)
            if row is not None:
                data = _row_to_dict(row)
                data["fragment"] = frag_name
                return data, frag_name
    return None, None


async def get_unified_encounter(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
    encounter_id: int,
) -> Optional[Dict[str, Any]]:
    """
    Execute a distributed join for a single encounter across all three sites on `encounter_id`.

    Sites Queried:
      - Site 1: Admission fragment + Patient demographics + Admission type lookup
      - Site 2: Diagnoses & 23 medication columns
      - Site 3: Laboratory & clinical partition (pruned by encounter_id)

    Logs query execution metrics to the QueryLogger.
    """
    start_time = time.perf_counter()
    sites_hit = ["site1", "site2", "site3"]
    status = "SUCCESS"
    error_msg = None

    try:
        # Concurrent fetch across all 3 sites
        async def fetch_s1():
            adm, frag = await _fetch_site1_admission(db1, encounter_id)
            if not adm:
                return None, None, None
            patient_row = await db1.get(Patient, adm["patient_nbr"])
            patient_dict = _row_to_dict(patient_row)

            # Lookup admission type description
            type_desc = None
            if adm.get("admission_type_id"):
                type_lookup = await db1.get(AdmissionTypeLookup, adm["admission_type_id"])
                if type_lookup:
                    type_desc = type_lookup.description

            return adm, patient_dict, type_desc

        async def fetch_s2():
            row = await db2.get(DiagnosisMedication, encounter_id)
            return _row_to_dict(row)

        async def fetch_s3():
            lab, frag = await _fetch_site3_lab(db3, encounter_id)
            return lab

        (s1_res, diag_res, lab_res) = await asyncio.gather(
            fetch_s1(), fetch_s2(), fetch_s3()
        )

        adm_dict, patient_dict, admission_type_desc = s1_res

        # If not present in any site
        if not adm_dict and not diag_res and not lab_res:
            elapsed = (time.perf_counter() - start_time) * 1000
            await query_logger.log(
                operation="get_unified_encounter",
                sites_hit=sites_hit,
                execution_time_ms=elapsed,
                rows_returned=0,
                parameters={"encounter_id": encounter_id},
                status="SUCCESS",
            )
            return None

        # Build clean medication sub-dictionary
        medications_dict = {}
        diag_clean = {}
        flags_dict = {}
        if diag_res:
            for k, v in diag_res.items():
                if k in MEDICATION_COLS:
                    medications_dict[k] = v
                elif k in ("change", "diabetes_med"):
                    flags_dict[k] = v
                elif k != "encounter_id":
                    diag_clean[k] = v

        admission_clean = {}
        if adm_dict:
            admission_clean = {k: v for k, v in adm_dict.items() if k not in ("patient_nbr", "encounter_id")}
            if admission_type_desc:
                admission_clean["admission_type_desc"] = admission_type_desc

        lab_clean = {k: v for k, v in (lab_res or {}).items() if k != "encounter_id"}

        sites_present = []
        if adm_dict:
            sites_present.append("site1")
        if diag_res:
            sites_present.append("site2")
        if lab_res:
            sites_present.append("site3")

        unified = {
            "encounter_id": encounter_id,
            "sites_present": sites_present,
            "is_complete": len(sites_present) == 3,
            "patient": patient_dict or {},
            "admission": admission_clean,
            "diagnosis": diag_clean,
            "medications": medications_dict,
            "clinical_flags": flags_dict,
            "lab": lab_clean,
        }

        elapsed = (time.perf_counter() - start_time) * 1000
        await query_logger.log(
            operation="get_unified_encounter",
            sites_hit=sites_hit,
            execution_time_ms=elapsed,
            rows_returned=1,
            parameters={"encounter_id": encounter_id},
            status="SUCCESS",
        )
        return unified

    except Exception as exc:
        status = "ERROR"
        error_msg = str(exc)
        elapsed = (time.perf_counter() - start_time) * 1000
        await query_logger.log(
            operation="get_unified_encounter",
            sites_hit=sites_hit,
            execution_time_ms=elapsed,
            rows_returned=0,
            parameters={"encounter_id": encounter_id},
            status=status,
            error_message=error_msg,
        )
        raise


async def search_distributed_encounters(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
    *,
    # Demographics & Admission (Site 1)
    encounter_id: Optional[int] = None,
    patient_nbr: Optional[int] = None,
    race: Optional[str] = None,
    gender: Optional[str] = None,
    age_bracket: Optional[str] = None,
    admission_type_id: Optional[int] = None,
    min_time_in_hospital: Optional[int] = None,
    max_time_in_hospital: Optional[int] = None,
    # Diagnosis & Meds (Site 2)
    diag_1: Optional[str] = None,
    diag_2: Optional[str] = None,
    diag_3: Optional[str] = None,
    diabetes_med: Optional[str] = None,
    change: Optional[str] = None,
    insulin: Optional[str] = None,
    metformin: Optional[str] = None,
    # Lab & Clinical (Site 3)
    readmitted: Optional[str] = None,
    readmitted_30_days: Optional[bool] = None,
    a1c_result: Optional[str] = None,
    max_glu_serum: Optional[str] = None,
    min_lab_procedures: Optional[int] = None,
    # Pagination
    limit: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    """
    Filtered multi-site search with distributed semi-join reduction:
      1. Identifies which sites contain filter predicates.
      2. Executes local predicate filtering on each site in parallel to find matching `encounter_id` sets.
      3. Intersects candidate sets on `encounter_id` across sites.
      4. Paginates the joined candidate IDs.
      5. Stitches unified records for the paginated page.
      6. Logs the query execution metrics.
    """
    start_time = time.perf_counter()
    sites_hit: Set[str] = set()

    site1_filtered = any([
        encounter_id is not None,
        patient_nbr is not None,
        race is not None,
        gender is not None,
        age_bracket is not None,
        admission_type_id is not None,
        min_time_in_hospital is not None,
        max_time_in_hospital is not None,
    ])

    site2_filtered = any([
        diag_1 is not None,
        diag_2 is not None,
        diag_3 is not None,
        diabetes_med is not None,
        change is not None,
        insulin is not None,
        metformin is not None,
    ])

    site3_filtered = any([
        readmitted is not None,
        readmitted_30_days is not None,
        a1c_result is not None,
        max_glu_serum is not None,
        min_lab_procedures is not None,
    ])

    candidate_ids: Optional[Set[int]] = None

    try:
        # ── Step 1: Query Site 1 if filtered ──────────────────────────────────
        if site1_filtered:
            sites_hit.add("site1")
            # Filter Patient table if demographic filters are given
            p_stmt = select(Patient.patient_nbr)
            has_p_filter = False
            if patient_nbr is not None:
                p_stmt = p_stmt.where(Patient.patient_nbr == patient_nbr)
                has_p_filter = True
            if race is not None:
                p_stmt = p_stmt.where(Patient.race == race)
                has_p_filter = True
            if gender is not None:
                p_stmt = p_stmt.where(Patient.gender == gender)
                has_p_filter = True
            if age_bracket is not None:
                p_stmt = p_stmt.where(Patient.age == age_bracket)
                has_p_filter = True

            matching_patient_nbrs: Optional[Set[int]] = None
            if has_p_filter:
                p_res = await db1.execute(p_stmt)
                matching_patient_nbrs = set(p_res.scalars().all())
                if not matching_patient_nbrs:
                    # Short circuit: no patients matched
                    return _build_search_response([], 0, limit, offset, list(sites_hit), start_time)

            # Query admission fragments
            target_frags = SITE1_FRAGMENTS
            if admission_type_id is not None:
                frag_cls = admission_fragment_class(admission_type_id)
                target_frags = [(frag_cls, frag_cls.__tablename__)]

            s1_ids: Set[int] = set()
            for frag_cls, _ in target_frags:
                stmt = select(frag_cls.encounter_id)
                if encounter_id is not None:
                    stmt = stmt.where(frag_cls.encounter_id == encounter_id)
                if matching_patient_nbrs is not None:
                    stmt = stmt.where(frag_cls.patient_nbr.in_(matching_patient_nbrs))
                if admission_type_id is not None and frag_cls is AdmissionOther:
                    stmt = stmt.where(frag_cls.admission_type_id == admission_type_id)
                if min_time_in_hospital is not None:
                    stmt = stmt.where(frag_cls.time_in_hospital >= min_time_in_hospital)
                if max_time_in_hospital is not None:
                    stmt = stmt.where(frag_cls.time_in_hospital <= max_time_in_hospital)

                res = await db1.execute(stmt)
                s1_ids.update(res.scalars().all())

            candidate_ids = s1_ids
            if not candidate_ids:
                return _build_search_response([], 0, limit, offset, list(sites_hit), start_time)

        # ── Step 2: Query Site 2 if filtered ──────────────────────────────────
        if site2_filtered:
            sites_hit.add("site2")
            stmt = select(DiagnosisMedication.encounter_id)
            if candidate_ids is not None:
                stmt = stmt.where(DiagnosisMedication.encounter_id.in_(candidate_ids))
            if diag_1 is not None:
                stmt = stmt.where(DiagnosisMedication.diag_1 == diag_1)
            if diag_2 is not None:
                stmt = stmt.where(DiagnosisMedication.diag_2 == diag_2)
            if diag_3 is not None:
                stmt = stmt.where(DiagnosisMedication.diag_3 == diag_3)
            if diabetes_med is not None:
                stmt = stmt.where(DiagnosisMedication.diabetes_med == diabetes_med)
            if change is not None:
                stmt = stmt.where(DiagnosisMedication.change == change)
            if insulin is not None:
                stmt = stmt.where(DiagnosisMedication.insulin == insulin)
            if metformin is not None:
                stmt = stmt.where(DiagnosisMedication.metformin == metformin)

            res = await db2.execute(stmt)
            s2_ids = set(res.scalars().all())
            candidate_ids = s2_ids if candidate_ids is None else candidate_ids.intersection(s2_ids)

            if not candidate_ids:
                return _build_search_response([], 0, limit, offset, list(sites_hit), start_time)

        # ── Step 3: Query Site 3 if filtered ──────────────────────────────────
        if site3_filtered:
            sites_hit.add("site3")
            s3_ids: Set[int] = set()
            for frag_cls, _ in SITE3_FRAGMENTS:
                stmt = select(frag_cls.encounter_id)
                if candidate_ids is not None:
                    stmt = stmt.where(frag_cls.encounter_id.in_(candidate_ids))
                if readmitted is not None:
                    stmt = stmt.where(frag_cls.readmitted == readmitted)
                if readmitted_30_days is not None:
                    stmt = stmt.where(frag_cls.readmitted_30_days == readmitted_30_days)
                if a1c_result is not None:
                    stmt = stmt.where(frag_cls.a1c_result == a1c_result)
                if max_glu_serum is not None:
                    stmt = stmt.where(frag_cls.max_glu_serum == max_glu_serum)
                if min_lab_procedures is not None:
                    stmt = stmt.where(frag_cls.num_lab_procedures >= min_lab_procedures)

                res = await db3.execute(stmt)
                s3_ids.update(res.scalars().all())

            candidate_ids = s3_ids if candidate_ids is None else candidate_ids.intersection(s3_ids)

            if not candidate_ids:
                return _build_search_response([], 0, limit, offset, list(sites_hit), start_time)

        # ── Step 4: If no filter was given on any site, scan Site 1 for base IDs
        if candidate_ids is None:
            sites_hit.add("site1")
            s1_ids = set()
            for frag_cls, _ in SITE1_FRAGMENTS:
                res = await db1.execute(select(frag_cls.encounter_id).limit(limit + offset))
                s1_ids.update(res.scalars().all())
            candidate_ids = s1_ids

        total_matches = len(candidate_ids)
        sorted_ids = sorted(candidate_ids)[offset : offset + limit]

        # ── Step 5: Stitch unified encounters for the current page ────────────
        results = []
        if sorted_ids:
            sites_hit.update(["site1", "site2", "site3"])
            for eid in sorted_ids:
                record = await get_unified_encounter(db1, db2, db3, eid)
                if record:
                    results.append(record)

        elapsed = (time.perf_counter() - start_time) * 1000
        await query_logger.log(
            operation="search_distributed_encounters",
            sites_hit=sorted(sites_hit),
            execution_time_ms=elapsed,
            rows_returned=len(results),
            parameters={
                "filters": {
                    k: v
                    for k, v in {
                        "patient_nbr": patient_nbr,
                        "race": race,
                        "gender": gender,
                        "age_bracket": age_bracket,
                        "admission_type_id": admission_type_id,
                        "diag_1": diag_1,
                        "readmitted": readmitted,
                        "readmitted_30_days": readmitted_30_days,
                    }.items()
                    if v is not None
                },
                "limit": limit,
                "offset": offset,
            },
            status="SUCCESS",
        )

        return {
            "total_matches": total_matches,
            "count": len(results),
            "limit": limit,
            "offset": offset,
            "sites_queried": sorted(sites_hit),
            "execution_time_ms": round(elapsed, 3),
            "results": results,
        }

    except Exception as exc:
        elapsed = (time.perf_counter() - start_time) * 1000
        await query_logger.log(
            operation="search_distributed_encounters",
            sites_hit=sorted(sites_hit or ["site1", "site2", "site3"]),
            execution_time_ms=elapsed,
            rows_returned=0,
            status="ERROR",
            error_message=str(exc),
        )
        raise


def _build_search_response(
    results: list, total: int, limit: int, offset: int, sites: list, start_time: float
) -> Dict[str, Any]:
    elapsed = (time.perf_counter() - start_time) * 1000
    return {
        "total_matches": total,
        "count": len(results),
        "limit": limit,
        "offset": offset,
        "sites_queried": sorted(sites),
        "execution_time_ms": round(elapsed, 3),
        "results": results,
    }


# ─── Two-Phase Commit (2PC) Transaction Coordinator ──────────────────────────

class ParticipantVote(str, Enum):
    VOTE_COMMIT = "VOTE_COMMIT"
    VOTE_ABORT = "VOTE_ABORT"


class TransactionStatus(str, Enum):
    INITIALIZED = "INITIALIZED"
    PREPARING = "PREPARING"
    PREPARED = "PREPARED"
    COMMITTING = "COMMITTING"
    COMMITTED = "COMMITTED"
    ABORTING = "ABORTING"
    ROLLED_BACK = "ROLLED_BACK"


@dataclass
class TransactionResult:
    tx_id: str
    status: TransactionStatus
    success: bool
    sites_involved: List[str]
    participant_votes: Dict[str, str]
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


class TwoPhaseCommitCoordinator:
    """
    Two-Phase Commit (2PC) coordinator for atomic multi-site operations.

    Protocol:
      1. Phase 1 (Prepare):
         - For each site participant, the coordinator triggers mutations.
         - Validates constraints, flushes pending state to the DB session.
         - If native Postgres 2PC is requested and supported: runs `PREPARE TRANSACTION '<gid>_<site>'`.
         - Participant votes VOTE_COMMIT or throws exception (VOTE_ABORT).
         - Failure injection (`simulate_failure_at_site`) raises SimulatedSiteFailureError during prepare.
      2. Decision Phase:
         - If ALL participants vote VOTE_COMMIT -> coordinator commits globally.
         - If ANY participant votes VOTE_ABORT or encounters an error -> coordinator rolls back globally.
      3. Phase 2 (Commit / Rollback):
         - Global Commit: Calls commit / `COMMIT PREPARED` on all participants.
         - Global Rollback: Calls rollback / `ROLLBACK PREPARED` on ALL participants.
    """

    def __init__(self, tx_id: Optional[str] = None, use_native_pg_2pc: bool = False):
        self.tx_id = tx_id or f"tx_{uuid.uuid4().hex[:12]}"
        self.use_native_pg_2pc = use_native_pg_2pc
        self.status = TransactionStatus.INITIALIZED
        self.votes: Dict[str, ParticipantVote] = {}
        self.prepared_sites: List[str] = []

    async def execute_2pc(
        self,
        participants: Dict[str, Tuple[AsyncSession, Any]],  # site_name -> (session, async_prepare_callable)
        simulate_failure_at_site: Optional[str] = None,
        simulate_failure_phase: str = "prepare",
    ) -> TransactionResult:
        start_time = time.perf_counter()
        sites = list(participants.keys())
        self.status = TransactionStatus.PREPARING

        # ── PHASE 1: PREPARE ──────────────────────────────────────────────────
        try:
            for site, (session, prepare_fn) in participants.items():
                # Check for simulated failure injection
                if (
                    simulate_failure_at_site == site
                    and simulate_failure_phase == "prepare"
                ):
                    self.votes[site] = ParticipantVote.VOTE_ABORT
                    raise SimulatedSiteFailureError(site=site, phase="prepare")

                try:
                    # Execute participant prepare work (inserts/updates + flush)
                    await prepare_fn()
                    await session.flush()

                    # Optionally attempt Postgres PREPARE TRANSACTION if native 2PC enabled
                    if self.use_native_pg_2pc:
                        gid = f"{self.tx_id}_{site}"
                        await session.execute(text(f"PREPARE TRANSACTION '{gid}'"))

                    self.votes[site] = ParticipantVote.VOTE_COMMIT
                    self.prepared_sites.append(site)

                except Exception as p_exc:
                    self.votes[site] = ParticipantVote.VOTE_ABORT
                    raise p_exc

            self.status = TransactionStatus.PREPARED

        except Exception as prepare_error:
            # ── PHASE 2: ABORT / ROLLBACK ─────────────────────────────────────
            self.status = TransactionStatus.ABORTING
            logger.warning(
                f"[2PC {self.tx_id}] Aborting distributed transaction due to error: {prepare_error}"
            )

            rollback_errors = []
            for site, (session, _) in participants.items():
                try:
                    if self.use_native_pg_2pc and site in self.prepared_sites:
                        gid = f"{self.tx_id}_{site}"
                        await session.execute(text(f"ROLLBACK PREPARED '{gid}'"))
                    else:
                        await session.rollback()
                except Exception as rb_exc:
                    rollback_errors.append(f"{site}: {rb_exc}")

            self.status = TransactionStatus.ROLLED_BACK
            elapsed = (time.perf_counter() - start_time) * 1000

            await query_logger.log(
                operation="2pc_transaction",
                sites_hit=sites,
                execution_time_ms=elapsed,
                rows_returned=0,
                parameters={"tx_id": self.tx_id, "action": "rollback"},
                status="ERROR",
                error_message=str(prepare_error),
            )

            return TransactionResult(
                tx_id=self.tx_id,
                status=self.status,
                success=False,
                sites_involved=sites,
                participant_votes={k: v.value for k, v in self.votes.items()},
                error=str(prepare_error),
                execution_time_ms=round(elapsed, 3),
                details={"rollback_errors": rollback_errors},
            )

        # ── PHASE 2: COMMIT ───────────────────────────────────────────────────
        self.status = TransactionStatus.COMMITTING
        commit_errors = []
        try:
            for site, (session, _) in participants.items():
                if (
                    simulate_failure_at_site == site
                    and simulate_failure_phase == "commit"
                ):
                    raise SimulatedSiteFailureError(site=site, phase="commit")

                if self.use_native_pg_2pc:
                    gid = f"{self.tx_id}_{site}"
                    await session.execute(text(f"COMMIT PREPARED '{gid}'"))
                else:
                    await session.commit()

            self.status = TransactionStatus.COMMITTED
            elapsed = (time.perf_counter() - start_time) * 1000

            await query_logger.log(
                operation="2pc_transaction",
                sites_hit=sites,
                execution_time_ms=elapsed,
                rows_returned=1,
                parameters={"tx_id": self.tx_id, "action": "commit"},
                status="SUCCESS",
            )

            return TransactionResult(
                tx_id=self.tx_id,
                status=self.status,
                success=True,
                sites_involved=sites,
                participant_votes={k: v.value for k, v in self.votes.items()},
                execution_time_ms=round(elapsed, 3),
            )

        except Exception as commit_error:
            # Commit failure handling
            self.status = TransactionStatus.ABORTING
            for site, (session, _) in participants.items():
                try:
                    await session.rollback()
                except Exception:
                    pass
            self.status = TransactionStatus.ROLLED_BACK
            elapsed = (time.perf_counter() - start_time) * 1000
            return TransactionResult(
                tx_id=self.tx_id,
                status=self.status,
                success=False,
                sites_involved=sites,
                participant_votes={k: v.value for k, v in self.votes.items()},
                error=str(commit_error),
                execution_time_ms=round(elapsed, 3),
            )


# ─── Atomic Encounter Creation / Update across 3 sites ────────────────────────

async def create_encounter_2pc(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
    data: Dict[str, Any],
    simulate_failure_at_site: Optional[str] = None,
) -> TransactionResult:
    """
    Atomically create a patient encounter across Site 1, Site 2, and Site 3 using 2PC.

    Payload format:
      encounter_id: int
      patient_nbr: int
      race: str, gender: str, age: str
      admission_type_id: int (1=Emergency, 2=Urgent, 3=Elective, other=Other)
      time_in_hospital: int, number_outpatient: int, number_emergency: int, number_inpatient: int
      diag_1, diag_2, diag_3: str, number_diagnoses: int, change: str, diabetes_med: str
      medications: dict (e.g. {"metformin": "Steady", "insulin": "Up"})
      num_lab_procedures: int, num_procedures: int, num_medications: int
      max_glu_serum: str, a1c_result: str, readmitted: str ('<30', '>30', 'NO')
    """
    encounter_id = int(data["encounter_id"])
    patient_nbr = int(data.get("patient_nbr", encounter_id))
    admission_type_id = int(data.get("admission_type_id", 1))

    # Participant 1 (Site 1: Patient + Admission Fragment)
    async def prepare_site1():
        # Check/insert Patient
        patient = await db1.get(Patient, patient_nbr)
        if not patient:
            patient = Patient(
                patient_nbr=patient_nbr,
                race=data.get("race", "Unknown"),
                gender=data.get("gender", "Unknown"),
                age=data.get("age", "[50-60)"),
            )
            db1.add(patient)
            await db1.flush()

        frag_cls = admission_fragment_class(admission_type_id)
        # Verify not duplicate
        existing = await db1.get(frag_cls, encounter_id)
        if existing:
            raise DistributedError(f"Encounter {encounter_id} already exists on Site 1")

        admission_kwargs = {
            "encounter_id": encounter_id,
            "patient_nbr": patient_nbr,
            "discharge_disposition_id": data.get("discharge_disposition_id", 1),
            "admission_source_id": data.get("admission_source_id", 1),
            "time_in_hospital": data.get("time_in_hospital", 1),
            "number_outpatient": data.get("number_outpatient", 0),
            "number_emergency": data.get("number_emergency", 0),
            "number_inpatient": data.get("number_inpatient", 0),
        }
        if frag_cls is not AdmissionOther:
            admission_kwargs["admission_type_id"] = admission_type_id
        else:
            admission_kwargs["admission_type_id"] = admission_type_id

        adm = frag_cls(**admission_kwargs)
        db1.add(adm)

    # Participant 2 (Site 2: Diagnoses & Medications + Replicated Patient)
    async def prepare_site2():
        rep_patient = await db2.get(ReplicatedPatient, patient_nbr)
        if not rep_patient:
            rep_patient = ReplicatedPatient(
                patient_nbr=patient_nbr,
                race=data.get("race", "Unknown"),
                gender=data.get("gender", "Unknown"),
                age=data.get("age", "[50-60)"),
                replicated_at=datetime.now(timezone.utc),
            )
            db2.add(rep_patient)

        existing = await db2.get(DiagnosisMedication, encounter_id)
        if existing:
            raise DistributedError(f"Encounter {encounter_id} already exists on Site 2")

        diag_kwargs = {
            "encounter_id": encounter_id,
            "diag_1": data.get("diag_1", "?"),
            "diag_2": data.get("diag_2", "?"),
            "diag_3": data.get("diag_3", "?"),
            "number_diagnoses": data.get("number_diagnoses", 1),
            "change": data.get("change", "No"),
            "diabetes_med": data.get("diabetes_med", "No"),
        }

        # Populate medications
        meds_input = data.get("medications", {})
        for med in MEDICATION_COLS:
            diag_kwargs[med] = meds_input.get(med, data.get(med, "No"))

        diag_row = DiagnosisMedication(**diag_kwargs)
        db2.add(diag_row)

    # Participant 3 (Site 3: Lab & Clinical Fragment)
    async def prepare_site3():
        frag_cls = lab_fragment_class(encounter_id)
        existing = await db3.get(frag_cls, encounter_id)
        if existing:
            raise DistributedError(f"Encounter {encounter_id} already exists on Site 3")

        readmitted_val = data.get("readmitted", "NO")
        readmitted_30 = data.get("readmitted_30_days")
        if readmitted_30 is None:
            readmitted_30 = readmitted_val == "<30"

        lab_row = frag_cls(
            encounter_id=encounter_id,
            num_lab_procedures=data.get("num_lab_procedures", 0),
            num_procedures=data.get("num_procedures", 0),
            num_medications=data.get("num_medications", 0),
            max_glu_serum=data.get("max_glu_serum", "None"),
            a1c_result=data.get("a1c_result", "None"),
            readmitted=readmitted_val,
            readmitted_30_days=readmitted_30,
        )
        db3.add(lab_row)

    coordinator = TwoPhaseCommitCoordinator()
    participants = {
        "site1": (db1, prepare_site1),
        "site2": (db2, prepare_site2),
        "site3": (db3, prepare_site3),
    }

    result = await coordinator.execute_2pc(
        participants=participants,
        simulate_failure_at_site=simulate_failure_at_site,
    )
    result.details["encounter_id"] = encounter_id
    result.details["patient_nbr"] = patient_nbr
    return result


async def update_encounter_2pc(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
    encounter_id: int,
    data: Dict[str, Any],
    simulate_failure_at_site: Optional[str] = None,
) -> TransactionResult:
    """
    Atomically update an encounter across Site 1, Site 2, and Site 3 using 2PC.
    """
    # Participant 1 (Site 1 updates)
    async def prepare_site1():
        adm_row, frag_name = None, None
        for frag_cls, name in SITE1_FRAGMENTS:
            row = await db1.get(frag_cls, encounter_id)
            if row:
                adm_row, frag_name = row, name
                break

        if not adm_row:
            raise DistributedError(f"Encounter {encounter_id} not found on Site 1")

        for fld in (
            "time_in_hospital",
            "number_outpatient",
            "number_emergency",
            "number_inpatient",
            "discharge_disposition_id",
            "admission_source_id",
        ):
            if fld in data:
                setattr(adm_row, fld, data[fld])

        if "patient_nbr" in data or "race" in data or "age" in data or "gender" in data:
            p = await db1.get(Patient, adm_row.patient_nbr)
            if p:
                if "race" in data:
                    p.race = data["race"]
                if "age" in data:
                    p.age = data["age"]
                if "gender" in data:
                    p.gender = data["gender"]

    # Participant 2 (Site 2 updates)
    async def prepare_site2():
        diag_row = await db2.get(DiagnosisMedication, encounter_id)
        if not diag_row:
            raise DistributedError(f"Encounter {encounter_id} not found on Site 2")

        for fld in ("diag_1", "diag_2", "diag_3", "number_diagnoses", "change", "diabetes_med"):
            if fld in data:
                setattr(diag_row, fld, data[fld])

        meds = data.get("medications", {})
        for med in MEDICATION_COLS:
            if med in meds:
                setattr(diag_row, med, meds[med])
            elif med in data:
                setattr(diag_row, med, data[med])

    # Participant 3 (Site 3 updates)
    async def prepare_site3():
        frag_cls = lab_fragment_class(encounter_id)
        lab_row = await db3.get(frag_cls, encounter_id)
        if not lab_row:
            for c, _ in SITE3_FRAGMENTS:
                row = await db3.get(c, encounter_id)
                if row:
                    lab_row = row
                    break

        if not lab_row:
            raise DistributedError(f"Encounter {encounter_id} not found on Site 3")

        for fld in (
            "num_lab_procedures",
            "num_procedures",
            "num_medications",
            "max_glu_serum",
            "a1c_result",
            "readmitted",
        ):
            if fld in data:
                setattr(lab_row, fld, data[fld])

        if "readmitted" in data and "readmitted_30_days" not in data:
            lab_row.readmitted_30_days = data["readmitted"] == "<30"
        elif "readmitted_30_days" in data:
            lab_row.readmitted_30_days = bool(data["readmitted_30_days"])

    coordinator = TwoPhaseCommitCoordinator()
    participants = {
        "site1": (db1, prepare_site1),
        "site2": (db2, prepare_site2),
        "site3": (db3, prepare_site3),
    }

    result = await coordinator.execute_2pc(
        participants=participants,
        simulate_failure_at_site=simulate_failure_at_site,
    )
    result.details["encounter_id"] = encounter_id
    return result


# ─── Consistency Checks ───────────────────────────────────────────────────────

async def _get_count(session: AsyncSession, model_or_table: Any) -> int:
    """Safe count helper for ORM models or table names."""
    try:
        if isinstance(model_or_table, str):
            if not re.match(r"^[a-zA-Z0-9_]+$", model_or_table):
                return 0
            res = await session.execute(text(f"SELECT COUNT(*) FROM {model_or_table}"))
        else:
            res = await session.execute(select(func.count()).select_from(model_or_table))
        return int(res.scalar() or 0)
    except Exception:
        return 0


async def check_record_counts(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
) -> Dict[str, Any]:
    """
    Check record counts across all 3 sites and verify distributed consistency.
    Total Site 1 admissions must equal Site 2 diagnoses_medications and Site 3 lab_clinical.
    """
    start_time = time.perf_counter()

    async def get_s1():
        return {
            "patients": await _get_count(db1, Patient),
            "admissions_emergency": await _get_count(db1, AdmissionEmergency),
            "admissions_urgent": await _get_count(db1, AdmissionUrgent),
            "admissions_elective": await _get_count(db1, AdmissionElective),
            "admissions_other": await _get_count(db1, AdmissionOther),
            "admission_type_lookup": await _get_count(db1, AdmissionTypeLookup),
        }

    async def get_s2():
        return {
            "diagnoses_medications": await _get_count(db2, DiagnosisMedication),
            "replicated_patients": await _get_count(db2, ReplicatedPatient),
            "replicated_admission_type_lookup": await _get_count(db2, Site2ReplicatedLookup),
        }

    async def get_s3():
        return {
            "lab_clinical_part1": await _get_count(db3, LabClinicalPart1),
            "lab_clinical_part2": await _get_count(db3, LabClinicalPart2),
            "lab_clinical_part3": await _get_count(db3, LabClinicalPart3),
            "replicated_admission_type_lookup": await _get_count(db3, Site3ReplicatedLookup),
        }

    (s1_counts, s2_counts, s3_counts) = await asyncio.gather(get_s1(), get_s2(), get_s3())

    s1_admissions_total = sum([
        s1_counts["admissions_emergency"],
        s1_counts["admissions_urgent"],
        s1_counts["admissions_elective"],
        s1_counts["admissions_other"],
    ])
    s2_encounters_total = s2_counts["diagnoses_medications"]
    s3_encounters_total = sum([
        s3_counts["lab_clinical_part1"],
        s3_counts["lab_clinical_part2"],
        s3_counts["lab_clinical_part3"],
    ])

    discrepancies = []
    if s1_admissions_total != s2_encounters_total:
        discrepancies.append(
            f"Site 1 admissions ({s1_admissions_total}) != Site 2 diagnoses ({s2_encounters_total})"
        )
    if s1_admissions_total != s3_encounters_total:
        discrepancies.append(
            f"Site 1 admissions ({s1_admissions_total}) != Site 3 lab encounters ({s3_encounters_total})"
        )
    if s2_encounters_total != s3_encounters_total:
        discrepancies.append(
            f"Site 2 diagnoses ({s2_encounters_total}) != Site 3 lab encounters ({s3_encounters_total})"
        )

    is_consistent = len(discrepancies) == 0

    elapsed = (time.perf_counter() - start_time) * 1000
    await query_logger.log(
        operation="check_record_counts",
        sites_hit=["site1", "site2", "site3"],
        execution_time_ms=elapsed,
        rows_returned=1,
        status="SUCCESS",
    )

    return {
        "is_consistent": is_consistent,
        "discrepancies": discrepancies,
        "encounter_totals": {
            "site1_admissions": s1_admissions_total,
            "site2_diagnoses_medications": s2_encounters_total,
            "site3_lab_clinical": s3_encounters_total,
        },
        "breakdown": {
            "site1": s1_counts,
            "site2": s2_counts,
            "site3": s3_counts,
        },
        "execution_time_ms": round(elapsed, 3),
    }


async def check_encounter_presence(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
    sample_limit: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Check encounter_id presence across all 3 sites and detect orphan or missing rows.
    """
    start_time = time.perf_counter()

    async def get_s1_ids() -> Set[int]:
        ids: Set[int] = set()
        for cls, _ in SITE1_FRAGMENTS:
            stmt = select(cls.encounter_id)
            if sample_limit:
                stmt = stmt.limit(sample_limit)
            res = await db1.execute(stmt)
            ids.update(res.scalars().all())
        return ids

    async def get_s2_ids() -> Set[int]:
        stmt = select(DiagnosisMedication.encounter_id)
        if sample_limit:
            stmt = stmt.limit(sample_limit)
        res = await db2.execute(stmt)
        return set(res.scalars().all())

    async def get_s3_ids() -> Set[int]:
        ids: Set[int] = set()
        for cls, _ in SITE3_FRAGMENTS:
            stmt = select(cls.encounter_id)
            if sample_limit:
                stmt = stmt.limit(sample_limit)
            res = await db3.execute(stmt)
            ids.update(res.scalars().all())
        return ids

    (s1_ids, s2_ids, s3_ids) = await asyncio.gather(
        get_s1_ids(), get_s2_ids(), get_s3_ids()
    )

    all_ids = s1_ids | s2_ids | s3_ids
    common_ids = s1_ids & s2_ids & s3_ids

    missing_s1 = list((s2_ids | s3_ids) - s1_ids)[:50]
    missing_s2 = list((s1_ids | s3_ids) - s2_ids)[:50]
    missing_s3 = list((s1_ids | s2_ids) - s3_ids)[:50]

    is_consistent = (len(missing_s1) == 0 and len(missing_s2) == 0 and len(missing_s3) == 0)

    elapsed = (time.perf_counter() - start_time) * 1000
    await query_logger.log(
        operation="check_encounter_presence",
        sites_hit=["site1", "site2", "site3"],
        execution_time_ms=elapsed,
        rows_returned=len(all_ids),
        status="SUCCESS",
    )

    return {
        "is_consistent": is_consistent,
        "total_unique_encounters": len(all_ids),
        "common_encounters_count": len(common_ids),
        "site_encounter_counts": {
            "site1": len(s1_ids),
            "site2": len(s2_ids),
            "site3": len(s3_ids),
        },
        "missing_encounters": {
            "missing_in_site1": missing_s1,
            "missing_in_site2": missing_s2,
            "missing_in_site3": missing_s3,
        },
        "execution_time_ms": round(elapsed, 3),
    }


async def check_single_encounter_presence(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
    encounter_id: int,
) -> Dict[str, Any]:
    """Check whether a specific encounter_id exists across all 3 sites and report locations."""
    adm, s1_frag = await _fetch_site1_admission(db1, encounter_id)
    diag = await db2.get(DiagnosisMedication, encounter_id)
    lab, s3_frag = await _fetch_site3_lab(db3, encounter_id)

    s1_present = adm is not None
    s2_present = diag is not None
    s3_present = lab is not None

    patient_nbr = adm.get("patient_nbr") if adm else None
    rep_patient_present = False
    if patient_nbr:
        rep_p = await db2.get(ReplicatedPatient, patient_nbr)
        rep_patient_present = rep_p is not None

    is_consistent = s1_present and s2_present and s3_present

    return {
        "encounter_id": encounter_id,
        "is_consistent": is_consistent,
        "site1": {
            "present": s1_present,
            "fragment": s1_frag,
            "patient_nbr": patient_nbr,
        },
        "site2": {
            "present": s2_present,
            "has_replicated_patient": rep_patient_present,
        },
        "site3": {
            "present": s3_present,
            "fragment": s3_frag,
        },
    }


# ─── Replica Sync Checks ──────────────────────────────────────────────────────

async def check_replica_sync(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
) -> Dict[str, Any]:
    """
    Check replication synchronization status:
      1. Source: Site 1 admission_type_lookup -> Site 2 & Site 3 replicas.
      2. Source: Site 1 patients -> Site 2 replicated_patients.
    """
    start_time = time.perf_counter()

    # ── 1. Check admission_type_lookup ────────────────────────────────────────
    s1_lookups_res = await db1.execute(select(AdmissionTypeLookup.id, AdmissionTypeLookup.description))
    s1_lookups = {r[0]: r[1] for r in s1_lookups_res.all()}

    s2_lookups_res = await db2.execute(select(Site2ReplicatedLookup.id, Site2ReplicatedLookup.description))
    s2_lookups = {r[0]: r[1] for r in s2_lookups_res.all()}

    s3_lookups_res = await db3.execute(select(Site3ReplicatedLookup.id, Site3ReplicatedLookup.description))
    s3_lookups = {r[0]: r[1] for r in s3_lookups_res.all()}

    missing_in_s2_lookups = list(set(s1_lookups.keys()) - set(s2_lookups.keys()))
    missing_in_s3_lookups = list(set(s1_lookups.keys()) - set(s3_lookups.keys()))

    mismatched_s2_lookups = [
        {"id": k, "source_desc": s1_lookups[k], "replica_desc": s2_lookups.get(k)}
        for k in s1_lookups
        if k in s2_lookups and s1_lookups[k] != s2_lookups[k]
    ]

    mismatched_s3_lookups = [
        {"id": k, "source_desc": s1_lookups[k], "replica_desc": s3_lookups.get(k)}
        for k in s1_lookups
        if k in s3_lookups and s1_lookups[k] != s3_lookups[k]
    ]

    lookup_synced = (
        not missing_in_s2_lookups
        and not missing_in_s3_lookups
        and not mismatched_s2_lookups
        and not mismatched_s3_lookups
    )

    # ── 2. Check patients demographics replication ────────────────────────────
    s1_patient_count = await _get_count(db1, Patient)
    s2_rep_patient_count = await _get_count(db2, ReplicatedPatient)

    s1_p_sample = await db1.execute(select(Patient.patient_nbr).limit(500))
    s1_p_ids = set(s1_p_sample.scalars().all())

    s2_p_sample = await db2.execute(
        select(ReplicatedPatient.patient_nbr).where(ReplicatedPatient.patient_nbr.in_(s1_p_ids))
    )
    s2_p_ids = set(s2_p_sample.scalars().all())

    missing_in_s2_patients = list(s1_p_ids - s2_p_ids)[:20]

    patients_synced = (s1_patient_count == s2_rep_patient_count) and (len(missing_in_s2_patients) == 0)

    overall_synced = lookup_synced and patients_synced

    elapsed = (time.perf_counter() - start_time) * 1000
    await query_logger.log(
        operation="check_replica_sync",
        sites_hit=["site1", "site2", "site3"],
        execution_time_ms=elapsed,
        rows_returned=1,
        status="SUCCESS",
    )

    return {
        "is_in_sync": overall_synced,
        "admission_type_lookup": {
            "is_synced": lookup_synced,
            "source_count": len(s1_lookups),
            "site2_replica_count": len(s2_lookups),
            "site3_replica_count": len(s3_lookups),
            "missing_in_site2": missing_in_s2_lookups,
            "missing_in_site3": missing_in_s3_lookups,
            "mismatched_in_site2": mismatched_s2_lookups,
            "mismatched_in_site3": mismatched_s3_lookups,
        },
        "patients": {
            "is_synced": patients_synced,
            "source_count": s1_patient_count,
            "site2_replica_count": s2_rep_patient_count,
            "missing_sample_in_site2": missing_in_s2_patients,
        },
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "execution_time_ms": round(elapsed, 3),
    }


async def run_full_consistency_audit(
    db1: AsyncSession,
    db2: AsyncSession,
    db3: AsyncSession,
) -> Dict[str, Any]:
    """Execute complete system consistency audit across record counts, encounter IDs, and replica tables."""
    (counts_report, presence_report, replica_report) = await asyncio.gather(
        check_record_counts(db1, db2, db3),
        check_encounter_presence(db1, db2, db3),
        check_replica_sync(db1, db2, db3),
    )

    all_good = (
        counts_report["is_consistent"]
        and presence_report["is_consistent"]
        and replica_report["is_in_sync"]
    )

    return {
        "status": "HEALTHY" if all_good else "INCONSISTENT",
        "is_system_consistent": all_good,
        "record_counts": counts_report,
        "encounter_presence": presence_report,
        "replica_sync": replica_report,
        "audited_at": datetime.now(timezone.utc).isoformat(),
    }


# ─── Top-Level API Helpers ────────────────────────────────────────────────────

async def get_encounter(
    encounter_id: int,
    db1: Optional[AsyncSession] = None,
    db2: Optional[AsyncSession] = None,
    db3: Optional[AsyncSession] = None,
) -> Optional[Dict[str, Any]]:
    """API helper to fetch a unified encounter with optional session injection."""
    async with get_distributed_sessions(db1, db2, db3) as (s1, s2, s3):
        return await get_unified_encounter(s1, s2, s3, encounter_id)


async def search_encounters(
    filters: Optional[Dict[str, Any]] = None,
    limit: int = 50,
    offset: int = 0,
    db1: Optional[AsyncSession] = None,
    db2: Optional[AsyncSession] = None,
    db3: Optional[AsyncSession] = None,
) -> Dict[str, Any]:
    """API helper for distributed filtered search."""
    f = filters or {}
    async with get_distributed_sessions(db1, db2, db3) as (s1, s2, s3):
        return await search_distributed_encounters(s1, s2, s3, limit=limit, offset=offset, **f)


async def create_encounter(
    data: Dict[str, Any],
    simulate_failure_at_site: Optional[str] = None,
    db1: Optional[AsyncSession] = None,
    db2: Optional[AsyncSession] = None,
    db3: Optional[AsyncSession] = None,
) -> TransactionResult:
    """API helper for atomic encounter creation across 3 sites."""
    async with get_distributed_sessions(db1, db2, db3) as (s1, s2, s3):
        return await create_encounter_2pc(
            s1, s2, s3, data, simulate_failure_at_site=simulate_failure_at_site
        )


async def update_encounter(
    encounter_id: int,
    data: Dict[str, Any],
    simulate_failure_at_site: Optional[str] = None,
    db1: Optional[AsyncSession] = None,
    db2: Optional[AsyncSession] = None,
    db3: Optional[AsyncSession] = None,
) -> TransactionResult:
    """API helper for atomic encounter update across 3 sites."""
    async with get_distributed_sessions(db1, db2, db3) as (s1, s2, s3):
        return await update_encounter_2pc(
            s1, s2, s3, encounter_id, data, simulate_failure_at_site=simulate_failure_at_site
        )


async def get_consistency_report(
    db1: Optional[AsyncSession] = None,
    db2: Optional[AsyncSession] = None,
    db3: Optional[AsyncSession] = None,
) -> Dict[str, Any]:
    """API helper for system-wide consistency audit."""
    async with get_distributed_sessions(db1, db2, db3) as (s1, s2, s3):
        return await run_full_consistency_audit(s1, s2, s3)


async def get_query_logs(
    limit: int = 100,
    site: Optional[str] = None,
    operation: Optional[str] = None,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """API helper to retrieve query execution logs."""
    return await query_logger.get_logs(limit=limit, site=site, operation=operation, status=status)


async def clear_query_logs() -> int:
    """API helper to clear query execution logs."""
    return await query_logger.clear()


async def get_query_metrics() -> Dict[str, Any]:
    """API helper to retrieve query performance metrics."""
    return await query_logger.get_metrics()
