"""
app/routers/ddbms.py
---------------------
Distributed DBMS monitoring, fragmentation analysis, consistency audits,
and safe administrative query execution on each DB site.
All endpoints require the 'admin' role.
"""

import time
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_site1_db, get_site2_db, get_site3_db
from app.core.deps import require_admin
from app.db.site1_models import User
from app.services import db_health
from app.services.distributed import (
    check_record_counts,
    query_logger,
    run_full_consistency_audit,
)

router = APIRouter(prefix="/ddbms", tags=["Distributed Database Management (Admin)"])


# ─── Safe Query Whitelist ─────────────────────────────────────────────────────

SAFE_QUERY_WHITELIST: Dict[str, Dict[str, Any]] = {
    "site1_admissions_by_type": {
        "site": "site1",
        "title": "Admissions count by admission type",
        "description": "Aggregates across all 4 horizontal admission fragments.",
        "sql": """
            SELECT admission_type_id, COUNT(*) as total_admissions
            FROM (
                SELECT admission_type_id FROM admissions_emergency
                UNION ALL
                SELECT admission_type_id FROM admissions_urgent
                UNION ALL
                SELECT admission_type_id FROM admissions_elective
                UNION ALL
                SELECT admission_type_id FROM admissions_other
            ) sub
            GROUP BY admission_type_id
            ORDER BY total_admissions DESC;
        """,
    },
    "site1_demographics_summary": {
        "site": "site1",
        "title": "Patient demographics distribution",
        "description": "Patient count grouped by race and gender on Site 1.",
        "sql": """
            SELECT race, gender, COUNT(*) as patient_count
            FROM patients
            GROUP BY race, gender
            ORDER BY patient_count DESC
            LIMIT 15;
        """,
    },
    "site2_top_diagnoses": {
        "site": "site2",
        "title": "Top primary diagnoses",
        "description": "Most frequent ICD-9 diagnosis codes recorded on Site 2.",
        "sql": """
            SELECT diag_1, COUNT(*) as frequency
            FROM diagnoses_medications
            WHERE diag_1 IS NOT NULL
            GROUP BY diag_1
            ORDER BY frequency DESC
            LIMIT 10;
        """,
    },
    "site2_insulin_usage": {
        "site": "site2",
        "title": "Insulin administration vs treatment change",
        "description": "Cross-tabulation of insulin dosage changes on Site 2.",
        "sql": """
            SELECT insulin, change, COUNT(*) as total
            FROM diagnoses_medications
            GROUP BY insulin, change
            ORDER BY total DESC;
        """,
    },
    "site3_readmission_by_hba1c": {
        "site": "site3",
        "title": "Readmission outcomes by HbA1c result",
        "description": "Cross-tabulation across Site 3 range partitions.",
        "sql": """
            SELECT a1c_result, readmitted, COUNT(*) as total_count
            FROM (
                SELECT a1c_result, readmitted FROM lab_clinical_part1
                UNION ALL
                SELECT a1c_result, readmitted FROM lab_clinical_part2
                UNION ALL
                SELECT a1c_result, readmitted FROM lab_clinical_part3
            ) labs
            GROUP BY a1c_result, readmitted
            ORDER BY total_count DESC;
        """,
    },
    "site3_range_partition_counts": {
        "site": "site3",
        "title": "Range partition distribution",
        "description": "Row counts for each horizontal partition on Site 3.",
        "sql": """
            SELECT 'Part 1 (< 200,000)' as partition_name, COUNT(*) as count FROM lab_clinical_part1
            UNION ALL
            SELECT 'Part 2 (200k - 350k)' as partition_name, COUNT(*) as count FROM lab_clinical_part2
            UNION ALL
            SELECT 'Part 3 (>= 350,000)' as partition_name, COUNT(*) as count FROM lab_clinical_part3;
        """,
    },
}


class RunQueryRequest(BaseModel):
    query_key: str = Field(..., description="Key from the safe queries whitelist")
    params: Optional[Dict[str, Any]] = Field(default_factory=dict)


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/sites", summary="Check connectivity and version of all 3 DB sites")
async def get_dbms_sites(current_admin: User = Depends(require_admin)):
    """Health status and PostgreSQL version for Site 1, Site 2, and Site 3."""
    return await db_health.check_all_sites()


@router.get("/fragmentation", summary="Inspect database fragmentation scheme and counts")
async def get_fragmentation_scheme(
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """
    Returns the complete architectural breakdown of:
      - Site 1: Horizontal partitioning by admission_type_id (emergency, urgent, elective, other)
      - Site 2: Vertical partitioning of diagnoses & 23 medication columns + read-only replicas
      - Site 3: Horizontal range partitioning by encounter_id (< 200k, 200k-350k, >= 350k)
    """
    counts = await check_record_counts(db1, db2, db3)

    return {
        "architecture": {
            "site1": {
                "name": "Site 1 — Patient & Admission Data",
                "vertical_slice": "Patient demographics and admission encounters",
                "horizontal_fragmentation": {
                    "strategy": "Hash/List by admission_type_id",
                    "fragments": {
                        "admissions_emergency": {"condition": "admission_type_id = 1", "rows": counts["breakdown"]["site1"].get("admissions_emergency", 0)},
                        "admissions_urgent": {"condition": "admission_type_id = 2", "rows": counts["breakdown"]["site1"].get("admissions_urgent", 0)},
                        "admissions_elective": {"condition": "admission_type_id = 3", "rows": counts["breakdown"]["site1"].get("admissions_elective", 0)},
                        "admissions_other": {"condition": "admission_type_id NOT IN (1, 2, 3)", "rows": counts["breakdown"]["site1"].get("admissions_other", 0)},
                    },
                },
                "tables": ["patients", "admission_type_lookup", "admissions_emergency", "admissions_urgent", "admissions_elective", "admissions_other", "users", "audit_logs"],
            },
            "site2": {
                "name": "Site 2 — Diagnosis & Medication Data",
                "vertical_slice": "Clinical diagnostic codes and 23 antidiabetic medication columns",
                "horizontal_fragmentation": None,
                "replicated_tables": {
                    "replicated_admission_type_lookup": counts["breakdown"]["site2"].get("replicated_admission_type_lookup", 0),
                    "replicated_patients": counts["breakdown"]["site2"].get("replicated_patients", 0),
                },
                "tables": ["diagnoses_medications", "replicated_admission_type_lookup", "replicated_patients"],
            },
            "site3": {
                "name": "Site 3 — Laboratory & Clinical Outcomes",
                "vertical_slice": "Lab tests, procedure counts, and readmission outcome",
                "horizontal_fragmentation": {
                    "strategy": "Range partitioning by encounter_id",
                    "fragments": {
                        "lab_clinical_part1": {"range": "encounter_id < 200,000", "rows": counts["breakdown"]["site3"].get("lab_clinical_part1", 0)},
                        "lab_clinical_part2": {"range": "200,000 <= encounter_id < 350,000", "rows": counts["breakdown"]["site3"].get("lab_clinical_part2", 0)},
                        "lab_clinical_part3": {"range": "encounter_id >= 350,000", "rows": counts["breakdown"]["site3"].get("lab_clinical_part3", 0)},
                    },
                },
                "replicated_tables": {
                    "replicated_admission_type_lookup": counts["breakdown"]["site3"].get("replicated_admission_type_lookup", 0),
                },
                "tables": ["lab_clinical_part1", "lab_clinical_part2", "lab_clinical_part3", "replicated_admission_type_lookup"],
            },
        },
        "is_consistent": counts["is_consistent"],
        "discrepancies": counts["discrepancies"],
    }


@router.get("/query-log", summary="Inspect distributed query execution logs")
async def get_ddbms_query_log(
    limit: int = Query(default=50, ge=1, le=500),
    site: Optional[str] = Query(default=None),
    operation: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    current_admin: User = Depends(require_admin),
):
    """Retrieve in-memory distributed query logs showing sites hit, execution time, and status."""
    logs = await query_logger.get_logs(limit=limit, site=site, operation=operation, status=status)
    metrics = await query_logger.get_metrics()
    return {
        "metrics": metrics,
        "logs": logs,
    }


@router.get("/consistency", summary="Run multi-site consistency audit")
async def get_ddbms_consistency(
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """Audits record count match, orphan encounter IDs, and replica drift."""
    return await run_full_consistency_audit(db1, db2, db3)


@router.get("/run-query/whitelist", summary="List available safe demo queries")
async def list_whitelisted_queries(current_admin: User = Depends(require_admin)):
    """List available pre-approved demo queries."""
    return {
        "queries": [
            {
                "key": key,
                "site": meta["site"],
                "title": meta["title"],
                "description": meta["description"],
            }
            for key, meta in SAFE_QUERY_WHITELIST.items()
        ]
    }


@router.post("/run-query", summary="Execute a safe whitelisted demo query (Admin only)")
async def run_whitelisted_query(
    req: RunQueryRequest,
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """
    Execute a whitelisted parameterized query against one of the distributed DB sites.
    Arbitrary unapproved SQL statements are strictly rejected.
    """
    if req.query_key not in SAFE_QUERY_WHITELIST:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Query key '{req.query_key}' is not permitted. "
                f"Available safe query keys: {list(SAFE_QUERY_WHITELIST.keys())}"
            ),
        )

    q_info = SAFE_QUERY_WHITELIST[req.query_key]
    site = q_info["site"]
    raw_sql = q_info["sql"]

    # Select target session
    session_map = {"site1": db1, "site2": db2, "site3": db3}
    target_session = session_map[site]

    start_time = time.perf_counter()
    try:
        res = await target_session.execute(text(raw_sql), req.params or {})
        rows = [dict(r) for r in res.mappings().all()]
        elapsed = (time.perf_counter() - start_time) * 1000

        await query_logger.log(
            operation="admin_whitelisted_query",
            sites_hit=[site],
            execution_time_ms=elapsed,
            rows_returned=len(rows),
            parameters={"query_key": req.query_key, "params": req.params},
            status="SUCCESS",
        )

        return {
            "query_key": req.query_key,
            "title": q_info["title"],
            "target_site": site,
            "execution_time_ms": round(elapsed, 3),
            "row_count": len(rows),
            "columns": list(rows[0].keys()) if rows else [],
            "results": rows,
        }

    except Exception as exc:
        elapsed = (time.perf_counter() - start_time) * 1000
        await query_logger.log(
            operation="admin_whitelisted_query",
            sites_hit=[site],
            execution_time_ms=elapsed,
            rows_returned=0,
            parameters={"query_key": req.query_key},
            status="ERROR",
            error_message=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Query execution failed: {exc}",
        )
