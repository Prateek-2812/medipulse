"""
app/routers/xai.py
-------------------
FastAPI routes for Explainable AI (XAI) using SHAP:
  - GET /explain/{encounter_id}: Decomposes risk prediction for encounter from distributed DB.
  - GET /xai/global-importance: Global feature importance (mean |SHAP|).
  - POST /xai/explain: Explains arbitrary input clinical features.
Audits explanation requests in the audit log.
"""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_site1_db, get_site2_db, get_site3_db
from app.core.deps import require_healthcare_user
from app.db.site1_models import User
from app.services.audit import record_audit_log
from app.services.distributed import get_unified_encounter
from ml.explain import explain_prediction, global_importance

router = APIRouter(tags=["Explainable AI (XAI)"])


class ExplainRequest(BaseModel):
    encounter_features: Dict[str, Any]
    model_name: Optional[str] = "best"
    top_n: Optional[int] = Field(default=10, ge=1, le=50)


@router.get("/explain/{encounter_id}", summary="Explain readmission risk for an encounter from distributed DB")
async def explain_encounter_from_db(
    encounter_id: int,
    model_name: str = Query(default="best", description="Model: 'best', 'random_forest', or 'logistic_regression'"),
    top_n: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(require_healthcare_user),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """
    Fetch encounter across distributed sites and compute local SHAP explanations.
    Returns waterfall steps, bar chart data, plain-English summary, and non-causation disclaimer.
    Records access in audit log. Requires 'healthcare_user' or 'admin' role.
    """
    unified = await get_unified_encounter(db1, db2, db3, encounter_id)
    if not unified:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Encounter {encounter_id} not found across distributed DB sites",
        )
    try:
        explanation = explain_prediction(
            encounter_features=unified,
            model_name=model_name,
            top_n=top_n,
        )
        explanation["encounter_id"] = encounter_id

        # Record audit log
        patient_nbr = unified.get("patient", {}).get("patient_nbr")
        await record_audit_log(
            db1=db1,
            username=current_user.username,
            action="VIEW_EXPLANATION",
            encounter_id=encounter_id,
            patient_nbr=patient_nbr,
            user_id=current_user.id,
            details=f"SHAP explanation for encounter {encounter_id}",
        )

        return explanation

    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to explain encounter {encounter_id}: {exc}",
        )


@router.get("/xai/global-importance", summary="Get top 15 features by global mean |SHAP|")
async def get_global_importance(
    model_name: str = Query(default="best", description="Model name: 'best', 'random_forest', or 'logistic_regression'"),
    top_n: int = Query(default=15, ge=1, le=50),
    current_user: User = Depends(require_healthcare_user),
):
    """Return the population-level feature importance ranking computed via SHAP."""
    try:
        return global_importance(model_name=model_name, top_n=top_n)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to compute global feature importance: {exc}",
        )


@router.post("/xai/explain", summary="Explain readmission risk prediction for an input encounter payload")
async def explain_encounter(
    req: ExplainRequest,
    current_user: User = Depends(require_healthcare_user),
):
    """
    Decompose a patient encounter's readmission risk using SHAP.
    Returns waterfall steps, bar chart data, and a plain-English summary.
    """
    try:
        return explain_prediction(
            encounter_features=req.encounter_features,
            model_name=req.model_name or "best",
            top_n=req.top_n or 10,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to explain prediction: {exc}",
        )
