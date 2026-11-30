"""
app/routers/prediction.py
--------------------------
Clinical readmission risk prediction endpoints:
  - POST /predict: Predicts risk by encounter_id or arbitrary clinical feature payload.
  - GET /predict/{encounter_id}: Predicts risk directly for encounter in distributed DB.
  - GET /models/evaluation: Returns model evaluation metrics, comparison table, ROC curves.
Audits prediction actions in the audit log.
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
from ml.predict import get_model_metadata, predict_risk

router = APIRouter(tags=["Risk Prediction"])


class PredictRequest(BaseModel):
    encounter_id: Optional[int] = Field(default=None, description="Optional encounter_id to fetch from distributed DB")
    encounter_features: Optional[Dict[str, Any]] = Field(default=None, description="Direct clinical feature payload")
    model_name: Optional[str] = Field(default="best", description="Model name: 'best', 'random_forest', or 'logistic_regression'")


@router.post("/predict", summary="Predict 30-day readmission risk")
@router.post("/prediction/predict", include_in_schema=False)
async def predict_encounter_risk(
    req: PredictRequest,
    current_user: User = Depends(require_healthcare_user),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """
    Predict 30-day readmission risk probability and empirical risk category.
    Accepts either an `encounter_id` (fetched from distributed DB) or `encounter_features`.
    Requires healthcare_user or admin role. Records access in audit trail.
    """
    features: Dict[str, Any] = {}
    encounter_id = req.encounter_id

    if encounter_id is not None:
        unified = await get_unified_encounter(db1, db2, db3, encounter_id)
        if not unified:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Encounter {encounter_id} not found across distributed DB sites",
            )
        features = unified
    elif req.encounter_features:
        features = req.encounter_features
        encounter_id = features.get("encounter_id")
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'encounter_id' or 'encounter_features' must be provided",
        )

    patient_nbr = features.get("patient", {}).get("patient_nbr") if isinstance(features.get("patient"), dict) else features.get("patient_nbr")

    try:
        result = predict_risk(features, model_name=req.model_name or "best")
        if encounter_id is not None:
            result["encounter_id"] = encounter_id

        # Record audit log
        try:
            await record_audit_log(
                db1=db1,
                username=current_user.username,
                action="RUN_PREDICTION",
                encounter_id=encounter_id,
                patient_nbr=patient_nbr,
                user_id=current_user.id,
                details=f"Risk: {result['risk_category']} ({result['readmission_probability']:.1%})",
            )
        except Exception:
            pass

        return result

    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Prediction failed: {exc}",
        )


@router.get("/predict/{encounter_id}", summary="Predict risk for an encounter from distributed DB")
async def predict_from_db(
    encounter_id: int,
    model_name: str = Query(default="best"),
    current_user: User = Depends(require_healthcare_user),
    db1: AsyncSession = Depends(get_site1_db),
    db2: AsyncSession = Depends(get_site2_db),
    db3: AsyncSession = Depends(get_site3_db),
):
    """Fetch encounter across distributed sites, run prediction, and record audit log."""
    unified = await get_unified_encounter(db1, db2, db3, encounter_id)
    if not unified:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Encounter {encounter_id} not found across distributed DB sites",
        )
    try:
        result = predict_risk(unified, model_name=model_name)
        result["encounter_id"] = encounter_id

        patient_nbr = unified.get("patient", {}).get("patient_nbr")
        try:
            await record_audit_log(
                db1=db1,
                username=current_user.username,
                action="RUN_PREDICTION",
                encounter_id=encounter_id,
                patient_nbr=patient_nbr,
                user_id=current_user.id,
                details=f"Risk: {result['risk_category']} ({result['readmission_probability']:.1%})",
            )
        except Exception:
            pass
        return result
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Prediction failed for encounter {encounter_id}: {exc}",
        )


@router.get("/models/evaluation", summary="Get model evaluation metrics, comparison table, and thresholds")
@router.get("/prediction/metadata", include_in_schema=False)
async def get_models_evaluation(current_user: User = Depends(require_healthcare_user)):
    """
    Returns full model performance metrics:
      - Logistic Regression vs Random Forest test set comparison
      - Precision, Recall, F1, ROC-AUC, Accuracy, Confusion Matrices
      - ROC curve points (FPR, TPR, thresholds)
      - Empirical risk thresholds (Low, Medium, High)
    """
    metadata = get_model_metadata()
    if not metadata or "metrics" not in metadata:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Model evaluation artifacts not found. Please train models first.",
        )
    return metadata
