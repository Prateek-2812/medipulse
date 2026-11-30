"""
backend/ml/explain.py
----------------------
Explainable AI (XAI) service using SHAP (SHapley Additive exPlanations).

Provides:
  - `TreeExplainer` for Random Forest and `LinearExplainer` for Logistic Regression,
    both calibrated against a representative background sample.
  - Cached explainers for fast sub-millisecond API inference.
  - `global_importance(model_name="best", top_n=15)`:
      Computes overall feature importance using mean |SHAP| across background data.
  - `explain_prediction(encounter_features, model_name="best")`:
      Decomposes an individual prediction into positive/negative risk contributors,
      generates waterfall & bar chart data structures for frontend visualization,
      and produces a plain-English narrative summary.
  - Clear medical disclaimers explicitly documenting that explanations describe
    model statistical behavior, not clinical causation.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple, Union

# Paths
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

try:
    from ml.predict import (
        load_model,
        load_thresholds,
        map_icd9_to_group,
        prepare_features_df,
        predict_risk,
    )
    from ml.train import (
        ALL_FEATURE_COLS,
        CATEGORICAL_COLS,
        MEDICATION_COLS,
        NUMERICAL_COLS,
        load_dataset,
    )
except ImportError:
    from backend.ml.predict import (
        load_model,
        load_thresholds,
        map_icd9_to_group,
        prepare_features_df,
        predict_risk,
    )
    from backend.ml.train import (
        ALL_FEATURE_COLS,
        CATEGORICAL_COLS,
        MEDICATION_COLS,
        NUMERICAL_COLS,
        load_dataset,
    )

ARTIFACT_DIRS = [
    BACKEND_DIR / "ml" / "artifacts",
    REPO_ROOT / "ml_artifacts",
]

# Standard Medical Disclaimer
XAI_DISCLAIMER = (
    "These SHAP explanations describe internal model behavior and statistical feature "
    "contributions within the dataset. They do NOT establish medical or clinical causation."
)

# Human-friendly feature labels
FRIENDLY_NAMES: Dict[str, str] = {
    "num__time_in_hospital": "Time in Hospital (days)",
    "num__num_lab_procedures": "Number of Lab Procedures",
    "num__num_procedures": "Number of Procedures",
    "num__num_medications": "Number of Medications",
    "num__number_outpatient": "Prior Outpatient Visits",
    "num__number_emergency": "Prior Emergency Visits",
    "num__number_inpatient": "Prior Inpatient Admissions",
    "num__number_diagnoses": "Number of Diagnoses",
}

# Cache for initialized explainers & background samples
_EXPLAINER_CACHE: Dict[str, Dict[str, Any]] = {}
_GLOBAL_IMPORTANCE_CACHE: Dict[str, Dict[str, Any]] = {}


def _resolve_artifact_path(filename: str) -> Path:
    for adir in ARTIFACT_DIRS:
        cand = adir / filename
        if cand.exists():
            return cand
    return ARTIFACT_DIRS[0] / filename


def humanize_feature_name(raw_name: str) -> str:
    """Format encoded column name (e.g. cat__insulin_Up) into human-readable label."""
    if raw_name in FRIENDLY_NAMES:
        return FRIENDLY_NAMES[raw_name]

    if raw_name.startswith("cat__"):
        clean = raw_name[5:]
        if clean.startswith("diag_1_group_"):
            return f"Primary Diagnosis: {clean[13:]}"
        if clean.startswith("diag_2_group_"):
            return f"Secondary Diagnosis: {clean[13:]}"
        if clean.startswith("diag_3_group_"):
            return f"Additional Diagnosis: {clean[13:]}"
        if clean.startswith("a1c_result_"):
            return f"HbA1c Result: {clean[11:]}"
        if clean.startswith("max_glu_serum_"):
            return f"Glucose Serum: {clean[14:]}"
        if clean.startswith("admission_type_id_"):
            return f"Admission Type: ID {clean[18:]}"
        if clean.startswith("discharge_disposition_id_"):
            return f"Discharge Disposition: ID {clean[25:]}"
        if clean.startswith("admission_source_id_"):
            return f"Admission Source: ID {clean[20:]}"
        if clean.startswith("race_"):
            return f"Race: {clean[5:]}"
        if clean.startswith("gender_"):
            return f"Gender: {clean[7:]}"
        if clean.startswith("age_"):
            return f"Age Group: {clean[4:]}"
        if clean.startswith("change_"):
            return f"Medication Changed: {clean[7:]}"
        if clean.startswith("diabetes_med_"):
            return f"Diabetes Med Prescribed: {clean[13:]}"

        # Medications, e.g. insulin_Up -> "Insulin: Up"
        for med in MEDICATION_COLS:
            prefix = f"{med}_"
            if clean.startswith(prefix):
                val = clean[len(prefix):]
                return f"{med.replace('_', '-').title()}: {val}"

        return clean.replace("_", " ").title()

    if raw_name.startswith("num__"):
        return raw_name[5:].replace("_", " ").title()

    return raw_name.replace("_", " ").title()


def _get_background_sample(preprocessor: Any, sample_size: int = 100) -> np.ndarray:
    """Load or cache transformed background sample for SHAP explainers."""
    bg_file = _resolve_artifact_path("background_sample.joblib")
    if bg_file.exists():
        try:
            return joblib.load(bg_file)
        except Exception:
            pass

    # Sample from dataset
    df = load_dataset()
    sample_df = df[ALL_FEATURE_COLS].head(sample_size)
    bg_trans = preprocessor.transform(sample_df)

    # Cache background sample
    try:
        ARTIFACT_DIRS[0].mkdir(parents=True, exist_ok=True)
        joblib.dump(bg_trans, ARTIFACT_DIRS[0] / "background_sample.joblib")
    except Exception:
        pass

    return bg_trans


def get_cached_explainer(model_name: str = "best") -> Dict[str, Any]:
    """
    Get or initialize cached SHAP explainer for the chosen model.
    Uses TreeExplainer for Random Forest and LinearExplainer for Logistic Regression.
    """
    global _EXPLAINER_CACHE

    if model_name in _EXPLAINER_CACHE:
        return _EXPLAINER_CACHE[model_name]

    pipe = load_model(model_name)
    preprocessor = pipe.named_steps["preprocessor"]
    classifier = pipe.named_steps["classifier"]
    feature_names = [str(f) for f in preprocessor.get_feature_names_out()]

    # Background sample
    bg_sample = _get_background_sample(preprocessor, sample_size=100)

    # Initialize model-specific explainer
    if isinstance(classifier, RandomForestClassifier):
        explainer = shap.TreeExplainer(classifier, data=bg_sample)
        # TreeExplainer expected_value for binary classification is [p_0, p_1]
        ev = explainer.expected_value
        if hasattr(ev, "__len__") and len(ev) > 1:
            base_val = float(ev[1])
        else:
            base_val = float(ev)
        is_tree = True

    elif isinstance(classifier, LogisticRegression):
        explainer = shap.LinearExplainer(classifier, masker=bg_sample)
        # LinearExplainer outputs log-odds, base_value is expected log-odds
        ev = explainer.expected_value
        base_val = float(ev) if not hasattr(ev, "__len__") else float(ev[0])
        is_tree = False

    else:
        # Generic fallback
        explainer = shap.Explainer(classifier.predict_proba, bg_sample)
        base_val = 0.5
        is_tree = False

    cache_entry = {
        "explainer": explainer,
        "pipeline": pipe,
        "preprocessor": preprocessor,
        "classifier": classifier,
        "feature_names": feature_names,
        "bg_sample": bg_sample,
        "base_value": base_val,
        "is_tree": is_tree,
        "model_type": type(classifier).__name__,
        "model_name": model_name,
    }
    _EXPLAINER_CACHE[model_name] = cache_entry
    return cache_entry


# ─── Function 1: Global Feature Importance ────────────────────────────────────

def global_importance(model_name: str = "best", top_n: int = 15) -> Dict[str, Any]:
    """
    Return the top 15 features ranked by mean |SHAP| value across the background population.

    Args:
      model_name: "best", "random_forest", or "logistic_regression"
      top_n: Number of top features to return (default: 15)

    Returns:
      JSON-serializable dictionary with top features and chart-ready data.
    """
    global _GLOBAL_IMPORTANCE_CACHE

    cache_key = f"{model_name}_{top_n}"
    if cache_key in _GLOBAL_IMPORTANCE_CACHE:
        return _GLOBAL_IMPORTANCE_CACHE[cache_key]

    exp_data = get_cached_explainer(model_name)
    explainer = exp_data["explainer"]
    bg_sample = exp_data["bg_sample"]
    feature_names = exp_data["feature_names"]
    is_tree = exp_data["is_tree"]

    # Compute SHAP values over background sample
    shap_res = explainer(bg_sample)

    if is_tree and len(shap_res.shape) == 3:
        # Class 1 (readmission)
        shap_matrix = shap_res.values[:, :, 1]
    else:
        shap_matrix = shap_res.values

    # Mean |SHAP| across all background instances
    mean_abs_shap = np.mean(np.abs(shap_matrix), axis=0)

    # Sort descending
    sorted_indices = np.argsort(mean_abs_shap)[::-1][:top_n]
    max_val = float(mean_abs_shap[sorted_indices[0]]) if len(sorted_indices) > 0 else 1.0

    top_features = []
    for rank, idx in enumerate(sorted_indices, start=1):
        raw_feat = feature_names[idx]
        val = float(mean_abs_shap[idx])
        top_features.append({
            "rank": rank,
            "feature": raw_feat,
            "feature_name": humanize_feature_name(raw_feat),
            "mean_abs_shap": round(val, 4),
            "relative_importance_pct": round((val / (max_val + 1e-10)) * 100, 2),
        })

    result = {
        "model_used": exp_data["model_name"],
        "model_type": exp_data["model_type"],
        "top_n": top_n,
        "sample_size_evaluated": len(bg_sample),
        "top_features": top_features,
        "chart_data": [
            {
                "feature": f["feature_name"],
                "raw_feature": f["feature"],
                "importance": f["mean_abs_shap"],
                "relative_pct": f["relative_importance_pct"],
            }
            for f in top_features
        ],
        "disclaimer": XAI_DISCLAIMER,
    }

    _GLOBAL_IMPORTANCE_CACHE[cache_key] = result
    return result


# ─── Function 2: Explain Individual Prediction ────────────────────────────────

def _extract_raw_patient_value(
    raw_input: Dict[str, Any], raw_feature_name: str
) -> Any:
    """Retrieve the patient's actual input value for a given encoded feature."""
    if raw_feature_name.startswith("num__"):
        col = raw_feature_name[5:]
        return raw_input.get(col, 0)

    if raw_feature_name.startswith("cat__"):
        clean = raw_feature_name[5:]
        # Check diagnoses
        if clean.startswith("diag_1_group_"):
            return raw_input.get("diag_1", clean[13:])
        if clean.startswith("diag_2_group_"):
            return raw_input.get("diag_2", clean[13:])
        if clean.startswith("diag_3_group_"):
            return raw_input.get("diag_3", clean[13:])

        # Check medications
        for med in MEDICATION_COLS:
            if clean.startswith(f"{med}_"):
                return raw_input.get(med, "No")

        # Check other categoricals
        for col in ["race", "gender", "age", "admission_type_id", "discharge_disposition_id", "admission_source_id", "max_glu_serum", "a1c_result", "change", "diabetes_med"]:
            if clean.startswith(f"{col}_"):
                val = clean[len(col) + 1:]
                actual = raw_input.get(col)
                return actual if actual is not None else val

    return "Present"


def _generate_plain_english_summary(
    pred_prob: float,
    risk_category: str,
    top_positive: List[Dict[str, Any]],
    top_negative: List[Dict[str, Any]],
) -> str:
    """Generate a coherent, clinical-style plain English explanation of the prediction."""
    prob_pct = f"{pred_prob * 100:.1f}%"
    summary_parts = [
        f"The model predicted a {risk_category} risk of 30-day hospital readmission ({prob_pct} probability)."
    ]

    # Positive risk drivers (increase risk)
    if top_positive:
        pos_phrases = []
        for feat in top_positive[:3]:
            fname = feat["feature_name"]
            val = feat["feature_value"]
            impact = f"+{feat['shap_value']:.3f}"
            if str(val) not in ("Present", "Unknown", "Missing"):
                pos_phrases.append(f"{fname} (value: {val}, impact: {impact})")
            else:
                pos_phrases.append(f"{fname} (impact: {impact})")
        summary_parts.append(
            f"The primary factors driving elevated risk were: {'; '.join(pos_phrases)}."
        )

    # Negative / protective factors (decrease risk)
    if top_negative:
        neg_phrases = []
        for feat in top_negative[:2]:
            fname = feat["feature_name"]
            val = feat["feature_value"]
            impact = f"{feat['shap_value']:.3f}"
            if str(val) not in ("Present", "Unknown", "Missing"):
                neg_phrases.append(f"{fname} (value: {val}, impact: {impact})")
            else:
                neg_phrases.append(f"{fname} (impact: {impact})")
        summary_parts.append(
            f"Conversely, protective factors helping lower risk included: {'; '.join(neg_phrases)}."
        )

    return " ".join(summary_parts)


def explain_prediction(
    encounter_features: Union[Dict[str, Any], pd.Series, pd.DataFrame],
    model_name: str = "best",
    top_n: int = 10,
) -> Dict[str, Any]:
    """
    Decompose an individual encounter prediction into localized SHAP contributions.

    Args:
      encounter_features: Dictionary or DataFrame representing one patient encounter.
      model_name: "best", "random_forest", or "logistic_regression".
      top_n: Number of leading features to highlight (default: 10).

    Returns:
      JSON-serializable dictionary with:
        - predicted_probability and risk_category
        - top_features list with value, SHAP value, and direction
        - waterfall_data and bar_chart_data for frontend charts
        - plain_english_summary
        - disclaimer
    """
    # 1. Base prediction
    pred_result = predict_risk(encounter_features, model_name=model_name)
    pred_prob = pred_result["readmission_probability"]
    risk_category = pred_result["risk_category"]

    # 2. Get explainer & preprocess features
    exp_data = get_cached_explainer(model_name)
    explainer = exp_data["explainer"]
    preprocessor = exp_data["preprocessor"]
    feature_names = exp_data["feature_names"]
    is_tree = exp_data["is_tree"]
    base_value = exp_data["base_value"]

    df_ready = prepare_features_df(encounter_features)
    X_trans = preprocessor.transform(df_ready)

    # Raw flattened input for extracting patient values
    raw_dict: Dict[str, Any] = {}
    if isinstance(encounter_features, dict):
        for k, v in encounter_features.items():
            if isinstance(v, dict):
                raw_dict.update(v)
            else:
                raw_dict[k] = v
    elif hasattr(encounter_features, "to_dict"):
        raw_dict = encounter_features.iloc[0].to_dict() if isinstance(encounter_features, pd.DataFrame) else encounter_features.to_dict()

    # 3. Calculate SHAP values for single instance
    shap_res = explainer(X_trans)
    if is_tree and len(shap_res.shape) == 3:
        shap_values = shap_res.values[0, :, 1]
    else:
        shap_values = shap_res.values[0]

    # Convert to standard Python floats
    shap_values = np.asarray(shap_values, dtype=float)

    # 4. Rank features by absolute SHAP impact
    abs_shap = np.abs(shap_values)
    ranked_indices = np.argsort(abs_shap)[::-1][:top_n]

    all_features_data: List[Dict[str, Any]] = []
    top_positive: List[Dict[str, Any]] = []
    top_negative: List[Dict[str, Any]] = []

    for rank, idx in enumerate(ranked_indices, start=1):
        raw_feat = feature_names[idx]
        s_val = float(shap_values[idx])
        patient_val = _extract_raw_patient_value(raw_dict, raw_feat)
        direction = "increases_risk" if s_val > 0 else ("decreases_risk" if s_val < 0 else "neutral")

        item = {
            "rank": rank,
            "feature": raw_feat,
            "feature_name": humanize_feature_name(raw_feat),
            "feature_value": str(patient_val),
            "shap_value": round(s_val, 4),
            "abs_shap": round(abs(s_val), 4),
            "direction": direction,
            "direction_label": "Increases Risk" if s_val > 0 else "Decreases Risk",
        }
        all_features_data.append(item)

        if s_val > 0:
            top_positive.append(item)
        elif s_val < 0:
            top_negative.append(item)

    # 5. Build Waterfall Chart Structure (Recharts compatible)
    waterfall_steps: List[Dict[str, Any]] = [
        {
            "name": "Base Expected Risk",
            "feature": "base_value",
            "value": round(base_value, 4),
            "step_value": round(base_value, 4),
            "cumulative": round(base_value, 4),
            "type": "base",
            "color": "#94a3b8",
        }
    ]

    running_cumulative = base_value
    for item in all_features_data:
        running_cumulative += item["shap_value"]
        waterfall_steps.append({
            "name": item["feature_name"],
            "feature": item["feature"],
            "value": item["feature_value"],
            "step_value": item["shap_value"],
            "cumulative": round(running_cumulative, 4),
            "direction": item["direction"],
            "type": "step",
            "color": "#ef4444" if item["shap_value"] > 0 else "#10b981",
        })

    waterfall_steps.append({
        "name": "Predicted Risk",
        "feature": "final_prediction",
        "value": round(pred_prob, 4),
        "step_value": round(pred_prob, 4),
        "cumulative": round(pred_prob, 4),
        "type": "total",
        "color": "#6366f1",
    })

    # 6. Build Bar Chart Structure (signed delta from baseline)
    bar_chart_data = [
        {
            "feature": item["feature_name"],
            "raw_feature": item["feature"],
            "value": item["feature_value"],
            "shap_value": item["shap_value"],
            "abs_shap": item["abs_shap"],
            "direction": item["direction"],
            "color": "#ef4444" if item["shap_value"] > 0 else "#10b981",
        }
        for item in all_features_data
    ]

    # 7. Narrative Summary
    narrative = _generate_plain_english_summary(
        pred_prob, risk_category, top_positive, top_negative
    )

    return {
        "model_used": exp_data["model_name"],
        "model_type": exp_data["model_type"],
        "predicted_probability": pred_prob,
        "risk_category": risk_category,
        "thresholds": pred_result.get("thresholds", {}),
        "base_value": round(base_value, 4),
        "summary": narrative,
        "top_features": all_features_data,
        "waterfall_data": {
            "base_value": round(base_value, 4),
            "final_value": round(pred_prob, 4),
            "steps": waterfall_steps,
        },
        "bar_chart_data": bar_chart_data,
        "disclaimer": XAI_DISCLAIMER,
    }
