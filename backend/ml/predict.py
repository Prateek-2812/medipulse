"""
backend/ml/predict.py
----------------------
Inference module for 30-day diabetes readmission risk prediction.

Exposes:
  - `predict_risk(encounter_features, model_name="best") -> dict`:
      Predicts readmission probability and empirical risk category
      ("Low", "Medium", "High") for a single patient encounter.
  - `predict_risk_batch(encounters_data, model_name="best") -> list[dict]`:
      Batch risk prediction for multiple encounters.
  - `load_model(model_name="best")`:
      Cached model pipeline loader.
  - `load_thresholds()`:
      Load empirical risk thresholds from artifacts.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import joblib
import numpy as np
import pandas as pd

# Paths
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
ARTIFACT_DIRS = [
    BACKEND_DIR / "ml" / "artifacts",
    REPO_ROOT / "ml_artifacts",
    Path("/ml_artifacts"),
]

# Medication columns
MEDICATION_COLS = [
    "metformin", "repaglinide", "nateglinide", "chlorpropamide",
    "glimepiride", "acetohexamide", "glipizide", "glyburide",
    "tolbutamide", "pioglitazone", "rosiglitazone", "acarbose",
    "miglitol", "troglitazone", "tolazamide", "examide",
    "citoglipton", "insulin", "glyburide_metformin",
    "glipizide_metformin", "glimepiride_pioglitazone",
    "metformin_rosiglitazone", "metformin_pioglitazone",
]

NUMERICAL_COLS = [
    "time_in_hospital",
    "num_lab_procedures",
    "num_procedures",
    "num_medications",
    "number_outpatient",
    "number_emergency",
    "number_inpatient",
    "number_diagnoses",
]

# In-memory cache for loaded models and thresholds
_CACHE: Dict[str, Any] = {}


def _resolve_artifact_path(filename: str) -> Path:
    """Find file in known artifact directories."""
    for adir in ARTIFACT_DIRS:
        candidate = adir / filename
        if candidate.exists():
            return candidate
    # Default to first dir even if not created yet
    return ARTIFACT_DIRS[0] / filename


def load_thresholds() -> Dict[str, Any]:
    """Load empirical risk thresholds from artifacts, with safe fallback defaults."""
    if "thresholds" in _CACHE:
        return _CACHE["thresholds"]

    thresh_path = _resolve_artifact_path("thresholds.json")
    if thresh_path.exists():
        with open(thresh_path, "r") as f:
            data = json.load(f)
            _CACHE["thresholds"] = data
            return data

    # Default empirical fallbacks if training hasn't been run yet
    default_thresh = {
        "threshold_low": 0.35,
        "threshold_high": 0.60,
        "categories": {
            "Low": "< 0.35",
            "Medium": "[0.35, 0.60)",
            "High": ">= 0.60",
        },
        "disclaimer": (
            "Empirical risk categories chosen for demonstration from validation distributions, "
            "not clinical or medical standards."
        ),
    }
    return default_thresh


def load_model(model_name: str = "best"):
    """
    Load trained model pipeline from disk (cached in memory).
    model_name can be 'best', 'random_forest', or 'logistic_regression'.
    """
    cache_key = f"model_{model_name}"
    if cache_key in _CACHE:
        return _CACHE[cache_key]

    target_file = (
        "best_model.joblib" if model_name == "best"
        else f"{model_name}.joblib"
    )

    path = _resolve_artifact_path(target_file)
    if not path.exists():
        # Fallback to model.joblib
        fallback_path = _resolve_artifact_path("model.joblib")
        if fallback_path.exists():
            path = fallback_path
        else:
            raise FileNotFoundError(
                f"Trained model '{target_file}' not found in any artifact directory. "
                f"Please run `python backend/ml/train.py` first."
            )

    model = joblib.load(path)
    _CACHE[cache_key] = model
    return model


def map_icd9_to_group(code: Any) -> str:
    """Map raw ICD-9 diagnosis code to clinical category."""
    if pd.isna(code) or str(code).strip() in ("?", "", "nan", "None"):
        return "Missing"
    code_str = str(code).strip()
    if code_str.startswith("250"):
        return "Diabetes"
    try:
        val = float(code_str)
        if 390 <= val <= 459 or val == 785:
            return "Circulatory"
        elif 460 <= val <= 519 or val == 786:
            return "Respiratory"
        elif 520 <= val <= 579 or val == 787:
            return "Digestive"
        elif 580 <= val <= 629 or val == 788:
            return "Genitourinary"
        elif 140 <= val <= 239:
            return "Neoplasms"
        elif 710 <= val <= 739:
            return "Musculoskeletal"
        elif 800 <= val <= 999:
            return "Injury"
        else:
            return "Other"
    except ValueError:
        if code_str.startswith("V") or code_str.startswith("E"):
            return "External_Supplementary"
        return "Other"


def prepare_features_df(encounter_input: Union[Dict[str, Any], pd.Series, pd.DataFrame]) -> pd.DataFrame:
    """
    Format input features into a clean single-row or multi-row DataFrame
    ready for the trained sklearn ColumnTransformer pipeline.
    """
    if isinstance(encounter_input, dict):
        # Flatten nested structure if input comes from distributed get_unified_encounter
        flat: Dict[str, Any] = {}
        for k, v in encounter_input.items():
            if isinstance(v, dict):
                flat.update(v)
            else:
                flat[k] = v
        df = pd.DataFrame([flat])
    elif isinstance(encounter_input, pd.Series):
        df = pd.DataFrame([encounter_input.to_dict()])
    elif isinstance(encounter_input, pd.DataFrame):
        df = encounter_input.copy()
    else:
        raise TypeError(f"Unsupported encounter_features type: {type(encounter_input)}")

    # Ensure numerical columns
    for col in NUMERICAL_COLS:
        if col not in df.columns:
            df[col] = 0
        else:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # Ensure medication columns
    for med in MEDICATION_COLS:
        if med not in df.columns:
            df[med] = "No"
        else:
            df[med] = df[med].fillna("No").astype(str)

    # Ensure other categoricals
    for cat in ["race", "gender", "age", "admission_type_id", "discharge_disposition_id", "admission_source_id", "max_glu_serum", "a1c_result", "change", "diabetes_med"]:
        if cat not in df.columns:
            df[cat] = "Unknown"
        else:
            df[cat] = df[cat].fillna("Unknown").astype(str)

    # Group diagnosis codes
    for i in (1, 2, 3):
        col = f"diag_{i}"
        grp_col = f"diag_{i}_group"
        if grp_col not in df.columns:
            if col in df.columns:
                df[grp_col] = df[col].apply(map_icd9_to_group)
            else:
                df[grp_col] = "Missing"

    return df


def categorize_risk(prob: float, thresholds: Dict[str, Any]) -> str:
    """Categorize probability into Low, Medium, or High risk."""
    t_low = thresholds.get("threshold_low", 0.35)
    t_high = thresholds.get("threshold_high", 0.60)

    if prob < t_low:
        return "Low"
    elif prob < t_high:
        return "Medium"
    else:
        return "High"


def predict_risk(
    encounter_features: Union[Dict[str, Any], pd.Series, pd.DataFrame],
    model_name: str = "best",
) -> Dict[str, Any]:
    """
    Predict 30-day readmission risk probability and empirical risk category
    ("Low", "Medium", "High") for a single patient encounter.

    Args:
      encounter_features: Dict or Series of clinical attributes
      model_name: "best", "random_forest", or "logistic_regression"

    Returns:
      Dict with:
        - readmission_probability (float)
        - risk_category ("Low" | "Medium" | "High")
        - thresholds (dict of empirical cutoffs)
        - model_used (str)
        - disclaimer (str)
    """
    model = load_model(model_name)
    thresholds = load_thresholds()

    df_ready = prepare_features_df(encounter_features)
    prob = float(model.predict_proba(df_ready)[0, 1])
    risk_category = categorize_risk(prob, thresholds)

    return {
        "readmission_probability": round(prob, 4),
        "risk_category": risk_category,
        "thresholds": {
            "low": thresholds.get("threshold_low", 0.35),
            "high": thresholds.get("threshold_high", 0.60),
        },
        "model_used": model_name,
        "disclaimer": (
            "These risk categories are derived empirically from model validation distributions "
            "for demonstration and research purposes only, not clinical or medical standards."
        ),
    }


def predict_risk_batch(
    encounters_data: Union[List[Dict[str, Any]], pd.DataFrame],
    model_name: str = "best",
) -> List[Dict[str, Any]]:
    """Predict risk for a batch of patient encounters."""
    if isinstance(encounters_data, list):
        df_raw = pd.DataFrame(encounters_data)
    else:
        df_raw = encounters_data

    model = load_model(model_name)
    thresholds = load_thresholds()

    df_ready = prepare_features_df(df_raw)
    probs = model.predict_proba(df_ready)[:, 1]

    results = []
    for p in probs:
        p_val = round(float(p), 4)
        results.append({
            "readmission_probability": p_val,
            "risk_category": categorize_risk(p_val, thresholds),
            "thresholds": {
                "low": thresholds.get("threshold_low", 0.35),
                "high": thresholds.get("threshold_high", 0.60),
            },
            "model_used": model_name,
        })
    return results


def get_model_metadata() -> Dict[str, Any]:
    """Retrieve saved model performance metrics, confusion matrices, and ROC points."""
    metrics_path = _resolve_artifact_path("metrics.json")
    cm_path = _resolve_artifact_path("confusion_matrices.json")
    roc_path = _resolve_artifact_path("roc_curves.json")
    thresh_path = _resolve_artifact_path("thresholds.json")

    out: Dict[str, Any] = {}
    if metrics_path.exists():
        with open(metrics_path, "r") as f:
            out["metrics"] = json.load(f)
    if cm_path.exists():
        with open(cm_path, "r") as f:
            out["confusion_matrices"] = json.load(f)
    if roc_path.exists():
        with open(roc_path, "r") as f:
            out["roc_curves"] = json.load(f)
    if thresh_path.exists():
        with open(thresh_path, "r") as f:
            out["thresholds"] = json.load(f)
    return out
