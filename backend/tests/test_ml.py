"""
tests/test_ml.py
-----------------
Unit tests for the machine learning training pipeline and inference engine:
  - Model prediction with empirical risk categories
  - Batch predictions
  - Threshold validation and empirical documentation
  - Metric artifact structure validation
  - Data cleaning and ICD-9 grouping
"""

import json
from pathlib import Path
import pytest
import numpy as np
import pandas as pd

from ml.predict import (
    categorize_risk,
    get_model_metadata,
    load_model,
    load_thresholds,
    map_icd9_to_group,
    predict_risk,
    predict_risk_batch,
    prepare_features_df,
)
from ml.train import (
    ALL_FEATURE_COLS,
    NUMERICAL_COLS,
    CATEGORICAL_COLS,
    build_preprocessing_pipeline,
    clean_and_prepare_df,
    generate_synthetic_dataset,
    select_empirical_risk_thresholds,
)


def test_icd9_grouping():
    """Verify standard clinical categorization of ICD-9 codes."""
    assert map_icd9_to_group("250.01") == "Diabetes"
    assert map_icd9_to_group("250") == "Diabetes"
    assert map_icd9_to_group("414") == "Circulatory"
    assert map_icd9_to_group("428") == "Circulatory"
    assert map_icd9_to_group("486") == "Respiratory"
    assert map_icd9_to_group("530") == "Digestive"
    assert map_icd9_to_group("580") == "Genitourinary"
    assert map_icd9_to_group("150") == "Neoplasms"
    assert map_icd9_to_group("720") == "Musculoskeletal"
    assert map_icd9_to_group("850") == "Injury"
    assert map_icd9_to_group("?") == "Missing"
    assert map_icd9_to_group(None) == "Missing"


def test_clean_and_prepare_df():
    """Verify dataframe standardisation and target derivation."""
    raw_sample = pd.DataFrame([{
        "encounter_id": 101,
        "patient_nbr": 201,
        "race": "Caucasian",
        "gender": "Female",
        "age": "[60-70)",
        "admission_type_id": 1,
        "discharge_disposition_id": 1,
        "admission_source_id": 7,
        "time_in_hospital": 3,
        "num_lab_procedures": 40,
        "num_procedures": 1,
        "num_medications": 10,
        "number_outpatient": 0,
        "number_emergency": 0,
        "number_inpatient": 0,
        "number_diagnoses": 3,
        "diag_1": "250.01",
        "diag_2": "401",
        "diag_3": "272",
        "insulin": "Up",
        "change": "Ch",
        "diabetesMed": "Yes",
        "A1Cresult": ">8",
        "readmitted": "<30",
    }])

    cleaned = clean_and_prepare_df(raw_sample)
    assert cleaned["readmitted_30_days"].iloc[0] == 1
    assert cleaned["diabetes_med"].iloc[0] == "Yes"
    assert cleaned["a1c_result"].iloc[0] == ">8"
    assert cleaned["diag_1_group"].iloc[0] == "Diabetes"
    assert cleaned["diag_2_group"].iloc[0] == "Circulatory"


def test_empirical_threshold_selection():
    """Verify risk thresholds are calculated empirically and documented."""
    y_val = np.array([0] * 80 + [1] * 20)
    # Predicted probabilities where positives tend to have higher scores
    rng = np.random.default_rng(42)
    val_probs = np.clip(
        np.concatenate([rng.beta(2, 6, size=80), rng.beta(6, 3, size=20)]),
        0.0, 1.0,
    )

    thresholds = select_empirical_risk_thresholds(y_val, val_probs)
    assert "threshold_low" in thresholds
    assert "threshold_high" in thresholds
    assert thresholds["threshold_low"] < thresholds["threshold_high"]
    assert "empirically" in thresholds["disclaimer"].lower()


def test_predict_risk_single():
    """Verify predict_risk returns probability and correct risk category."""
    sample = {
        "race": "Caucasian",
        "gender": "Female",
        "age": "[60-70)",
        "admission_type_id": 1,
        "time_in_hospital": 6,
        "num_lab_procedures": 50,
        "num_procedures": 1,
        "num_medications": 18,
        "number_outpatient": 0,
        "number_emergency": 1,
        "number_inpatient": 2,
        "number_diagnoses": 5,
        "diag_1": "250.01",
        "insulin": "Up",
        "a1c_result": ">8",
        "change": "Ch",
        "diabetes_med": "Yes",
    }

    result = predict_risk(sample)
    assert "readmission_probability" in result
    assert 0.0 <= result["readmission_probability"] <= 1.0
    assert result["risk_category"] in ("Low", "Medium", "High")
    assert "disclaimer" in result


def test_predict_risk_batch():
    """Verify batch risk prediction."""
    samples = [
        {"time_in_hospital": 2, "number_inpatient": 0, "insulin": "No"},
        {"time_in_hospital": 10, "number_inpatient": 3, "insulin": "Up", "number_emergency": 2},
    ]

    results = predict_risk_batch(samples)
    assert len(results) == 2
    for r in results:
        assert "readmission_probability" in r
        assert r["risk_category"] in ("Low", "Medium", "High")


def test_artifacts_exist_and_valid():
    """Verify all saved ML artifacts exist on disk and have valid structures."""
    metadata = get_model_metadata()

    assert "metrics" in metadata
    assert "logistic_regression" in metadata["metrics"]["models"]
    assert "random_forest" in metadata["metrics"]["models"]

    # Check metrics fields
    rf_metrics = metadata["metrics"]["models"]["random_forest"]
    for key in ("roc_auc", "f1_score", "precision", "recall", "accuracy"):
        assert key in rf_metrics
        assert 0.0 <= rf_metrics[key] <= 1.0

    # Check confusion matrices
    assert "confusion_matrices" in metadata
    assert "random_forest" in metadata["confusion_matrices"]
    cm = metadata["confusion_matrices"]["random_forest"]
    for k in ("tn", "fp", "fn", "tp"):
        assert k in cm

    # Check ROC curves
    assert "roc_curves" in metadata
    assert "fpr" in metadata["roc_curves"]["random_forest"]
    assert "tpr" in metadata["roc_curves"]["random_forest"]

    # Check thresholds
    assert "thresholds" in metadata
    assert metadata["thresholds"]["threshold_low"] < metadata["thresholds"]["threshold_high"]
    assert "disclaimer" in metadata["thresholds"]
