"""
app/ml/predictor.py
-------------------
Thin wrapper around the trained sklearn model and SHAP explainer.
The actual model is loaded lazily from ML_ARTIFACTS_DIR or backend/ml/artifacts
so the API can start even before training has been run.
"""

from pathlib import Path
from typing import Any, Dict, Optional, Union
import joblib

from app.core.config import settings

_model = None
_explainer = None

ARTIFACT_DIRS = [
    Path(__file__).resolve().parent.parent.parent / "ml" / "artifacts",
    Path(settings.ml_artifacts_dir),
    Path(__file__).resolve().parent.parent.parent.parent / "ml_artifacts",
]


def _find_artifact(filename: str) -> Optional[Path]:
    for directory in ARTIFACT_DIRS:
        candidate = directory / filename
        if candidate.exists():
            return candidate
    return None


def load_artifacts() -> None:
    """Load model and SHAP explainer from disk (called once at startup)."""
    global _model, _explainer

    model_path = _find_artifact("model.joblib") or _find_artifact("best_model.joblib")
    explainer_path = _find_artifact("explainer.joblib")

    if model_path and model_path.exists():
        _model = joblib.load(model_path)
    if explainer_path and explainer_path.exists():
        _explainer = joblib.load(explainer_path)


def get_model():
    global _model
    if _model is None:
        load_artifacts()
    if _model is None:
        raise RuntimeError("Model not loaded. Run the training script first.")
    return _model


def get_explainer():
    global _explainer
    if _explainer is None:
        load_artifacts()
    if _explainer is None:
        raise RuntimeError("SHAP explainer not loaded. Run the training script first.")
    return _explainer


def predict_risk(encounter_features: Dict[str, Any]) -> Dict[str, Any]:
    """Delegate to ml.predict.predict_risk."""
    from ml.predict import predict_risk as _predict_risk
    return _predict_risk(encounter_features)
