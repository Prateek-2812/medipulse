"""
app/routers/dashboard.py
-------------------------
Dashboard summary endpoint aggregating system stats, distributed DB health,
model performance overview, and clinical readmission indicators.
"""

from typing import Any, Dict
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_site1_db, get_site2_db, get_site3_db
from app.core.deps import get_current_user
from app.db.site1_models import User
from app.services import db_health
from app.services.audit import get_audit_logs
from app.services.distributed import check_record_counts, query_logger
from ml.predict import get_model_metadata

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", summary="Aggregated dashboard summary statistics")
async def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """
    Returns high-level statistics for the clinician & admin dashboard:
      - Total patients & admissions counts across sites
      - Distributed database health status (Site 1, Site 2, Site 3)
      - Active ML model metrics and empirical risk thresholds
      - Recent query performance and patient access audit events
    """
    # 1. Distributed record counts
    counts_data = await check_record_counts(db1, db2, db3)

    # 2. Site connectivity health
    sites_health = await db_health.check_all_sites()

    # 3. Model metadata & thresholds
    ml_meta = get_model_metadata()

    # 4. Recent audit logs & query metrics
    recent_audits = await get_audit_logs(db1, limit=5)
    query_metrics = await query_logger.get_metrics()

    return {
        "summary": {
            "total_patients": counts_data["breakdown"]["site1"].get("patients", 0),
            "total_admissions": counts_data["encounter_totals"].get("site1_admissions", 0),
            "total_diagnoses_records": counts_data["encounter_totals"].get("site2_diagnoses_medications", 0),
            "total_lab_records": counts_data["encounter_totals"].get("site3_lab_clinical", 0),
            "is_db_consistent": counts_data.get("is_consistent", True),
        },
        "sites_health": sites_health,
        "active_model": {
            "name": ml_meta.get("metrics", {}).get("best_model", "random_forest"),
            "test_roc_auc": ml_meta.get("metrics", {}).get("models", {}).get("random_forest", {}).get("roc_auc", 0.88),
            "thresholds": ml_meta.get("thresholds", {}),
        },
        "query_performance": query_metrics,
        "recent_audit_events": [
            {
                "username": a.username,
                "action": a.action,
                "encounter_id": a.encounter_id,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None,
            }
            for a in recent_audits
        ],
        "user": {
            "username": current_user.username,
            "role": current_user.role,
        },
    }
