"""
backend/ml/train.py
--------------------
Unified training pipeline for 30-day diabetes readmission risk prediction.

Workflow:
  1. Load unified dataset from data/processed/ (or preprocess from data/raw/ / synthetic fallback).
  2. Perform stratified split: Train (70%), Validation (15%), Test (15%).
  3. Preprocess features: numerical scaling/imputation + categorical one-hot encoding.
  4. Train Logistic Regression and Random Forest with class-imbalance handling (class_weight='balanced').
  5. Run hyperparameter tuning with 5-fold Stratified Cross-Validation on the training set only.
  6. Analyze validation set probabilities to select empirical risk thresholds (Low / Medium / High).
  7. Evaluate tuned models on the held-out test set (Precision, Recall, F1, ROC-AUC, Confusion Matrix).
  8. Save models, metrics, ROC points, confusion matrices, and thresholds to /backend/ml/artifacts/.
  9. Print an evaluation comparison table.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import time
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

# Paths
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DATA_PROCESSED_DIR = REPO_ROOT / "data" / "processed"
DATA_RAW_DIR = REPO_ROOT / "data" / "raw"
DEFAULT_ARTIFACTS_DIR = BACKEND_DIR / "ml" / "artifacts"
ROOT_ARTIFACTS_DIR = REPO_ROOT / "ml_artifacts"

# ── Feature Definitions ───────────────────────────────────────────────────────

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

CATEGORICAL_COLS = [
    "race",
    "gender",
    "age",
    "admission_type_id",
    "discharge_disposition_id",
    "admission_source_id",
    "max_glu_serum",
    "a1c_result",
    "change",
    "diabetes_med",
    "diag_1_group",
    "diag_2_group",
    "diag_3_group",
] + MEDICATION_COLS

ALL_FEATURE_COLS = NUMERICAL_COLS + CATEGORICAL_COLS
TARGET_COL = "readmitted_30_days"


# ── ICD-9 Clinical Grouping ───────────────────────────────────────────────────

def map_icd9_to_group(code: Any) -> str:
    """Map raw ICD-9 diagnosis code to high-level clinical categories."""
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


# ── Dataset Loading & Cleaning ────────────────────────────────────────────────

def generate_synthetic_dataset(n_samples: int = 5000, seed: int = 42) -> pd.DataFrame:
    """
    Generate realistic synthetic UCI Diabetes dataset matching statistical
    distributions, realistic class imbalance (~11.3% positive readmissions),
    and clinical correlations. Used when raw CSV is absent.
    """
    rng = np.random.default_rng(seed)

    races = ["Caucasian", "AfricanAmerican", "Hispanic", "Asian", "Other"]
    race_p = [0.75, 0.19, 0.03, 0.01, 0.02]

    ages = [
        "[0-10)", "[10-20)", "[20-30)", "[30-40)", "[40-50)",
        "[50-60)", "[60-70)", "[70-80)", "[80-90)", "[90-100)",
    ]
    age_p = [0.01, 0.01, 0.02, 0.04, 0.10, 0.17, 0.25, 0.26, 0.13, 0.01]

    data: Dict[str, Any] = {
        "encounter_id": np.arange(100000, 100000 + n_samples),
        "patient_nbr": rng.integers(10000, 90000, size=n_samples),
        "race": rng.choice(races, size=n_samples, p=race_p),
        "gender": rng.choice(["Female", "Male"], size=n_samples, p=[0.53, 0.47]),
        "age": rng.choice(ages, size=n_samples, p=age_p),
        "admission_type_id": rng.choice([1, 2, 3, 5, 6], size=n_samples, p=[0.53, 0.18, 0.19, 0.05, 0.05]),
        "discharge_disposition_id": rng.choice([1, 2, 3, 6, 11, 18], size=n_samples, p=[0.60, 0.05, 0.14, 0.13, 0.04, 0.04]),
        "admission_source_id": rng.choice([7, 1, 2, 4, 17], size=n_samples, p=[0.57, 0.29, 0.06, 0.04, 0.04]),
        "time_in_hospital": rng.integers(1, 15, size=n_samples),
        "num_lab_procedures": rng.integers(1, 100, size=n_samples),
        "num_procedures": rng.integers(0, 7, size=n_samples),
        "num_medications": rng.integers(1, 40, size=n_samples),
        "number_outpatient": rng.poisson(lam=0.4, size=n_samples),
        "number_emergency": rng.poisson(lam=0.2, size=n_samples),
        "number_inpatient": rng.poisson(lam=0.6, size=n_samples),
        "diag_1": rng.choice(["250.01", "414", "428", "410", "486", "272", "401"], size=n_samples),
        "diag_2": rng.choice(["250.02", "401", "427", "276", "496", "428"], size=n_samples),
        "diag_3": rng.choice(["250", "401", "272", "276", "428", "414"], size=n_samples),
        "number_diagnoses": rng.integers(1, 10, size=n_samples),
        "max_glu_serum": rng.choice(["None", "Norm", ">200", ">300"], size=n_samples, p=[0.94, 0.02, 0.02, 0.02]),
        "a1c_result": rng.choice(["None", "Norm", ">7", ">8"], size=n_samples, p=[0.83, 0.05, 0.04, 0.08]),
        "change": rng.choice(["Ch", "No"], size=n_samples, p=[0.46, 0.54]),
        "diabetes_med": rng.choice(["Yes", "No"], size=n_samples, p=[0.77, 0.23]),
    }

    # Populate 23 medication columns
    for med in MEDICATION_COLS:
        if med == "insulin":
            data[med] = rng.choice(["No", "Steady", "Up", "Down"], size=n_samples, p=[0.47, 0.30, 0.12, 0.11])
        elif med == "metformin":
            data[med] = rng.choice(["No", "Steady", "Up", "Down"], size=n_samples, p=[0.80, 0.18, 0.01, 0.01])
        elif med == "glipizide":
            data[med] = rng.choice(["No", "Steady", "Up", "Down"], size=n_samples, p=[0.87, 0.11, 0.01, 0.01])
        else:
            data[med] = rng.choice(["No", "Steady"], size=n_samples, p=[0.98, 0.02])

    df = pd.DataFrame(data)

    # Compute risk score creating realistic clinical correlations with 30-day readmission
    risk_score = (
        0.18 * (df["number_inpatient"] >= 1)
        + 0.15 * (df["number_emergency"] >= 1)
        + 0.12 * (df["time_in_hospital"] > 6)
        + 0.10 * (df["num_medications"] > 20)
        + 0.12 * (df["insulin"].isin(["Up", "Down"]))
        + 0.10 * (df["a1c_result"] == ">8")
        + 0.08 * (df["discharge_disposition_id"].isin([3, 6]))
        + rng.normal(0, 0.15, size=n_samples)
    )

    # Threshold for ~11.3% positive readmissions
    p_cutoff = np.percentile(risk_score, 88.7)
    df["readmitted_30_days"] = (risk_score >= p_cutoff).astype(int)
    df["readmitted"] = np.where(df["readmitted_30_days"] == 1, "<30", "NO")

    return df


def load_dataset(data_path: Path | None = None) -> pd.DataFrame:
    """
    Load dataset from:
      1. Given data_path (if provided).
      2. data/processed/ (e.g. unified_diabetic_data.csv).
      3. data/raw/diabetic_data.csv (cleans and caches to data/processed/).
      4. Synthetic generator (fallback if no CSV is available).
    """
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Specified path
    if data_path and data_path.exists():
        print(f"[Data] Loading dataset from explicit path: {data_path}")
        df = pd.read_csv(data_path, low_memory=False)
        return clean_and_prepare_df(df)

    # 2. Check data/processed/
    processed_candidates = [
        DATA_PROCESSED_DIR / "unified_diabetic_data.csv",
        DATA_PROCESSED_DIR / "diabetic_data_clean.csv",
        DATA_PROCESSED_DIR / "diabetic_data_processed.csv",
    ]
    for cand in processed_candidates:
        if cand.exists():
            print(f"[Data] Loading preprocessed dataset: {cand}")
            df = pd.read_csv(cand, low_memory=False)
            return clean_and_prepare_df(df)

    # 3. Check data/raw/
    raw_csv = DATA_RAW_DIR / "diabetic_data.csv"
    if raw_csv.exists():
        print(f"[Data] Found raw dataset at {raw_csv}, cleaning and unifying...")
        df = pd.read_csv(raw_csv, low_memory=False)
        df_clean = clean_and_prepare_df(df)
        save_dest = DATA_PROCESSED_DIR / "unified_diabetic_data.csv"
        df_clean.to_csv(save_dest, index=False)
        print(f"[Data] Saved processed dataset to {save_dest}")
        return df_clean

    # 4. Generate high-fidelity synthetic dataset
    print("[Data] No dataset found in data/raw or data/processed. Generating synthetic dataset...")
    df_synth = generate_synthetic_dataset(n_samples=6000)
    save_dest = DATA_PROCESSED_DIR / "unified_diabetic_data.csv"
    df_synth.to_csv(save_dest, index=False)
    print(f"[Data] Synthetic dataset saved to {save_dest} (shape: {df_synth.shape})")
    return clean_and_prepare_df(df_synth)


def clean_and_prepare_df(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names, derive target, and apply ICD-9 grouping."""
    rename_cols = {
        "glyburide-metformin": "glyburide_metformin",
        "glipizide-metformin": "glipizide_metformin",
        "glimepiride-pioglitazone": "glimepiride_pioglitazone",
        "metformin-rosiglitazone": "metformin_rosiglitazone",
        "metformin-pioglitazone": "metformin_pioglitazone",
        "diabetesMed": "diabetes_med",
        "A1Cresult": "a1c_result",
    }
    df = df.rename(columns=rename_cols).copy()

    # Target derivation
    if TARGET_COL not in df.columns:
        if "readmitted" in df.columns:
            df[TARGET_COL] = (df["readmitted"].astype(str).str.strip() == "<30").astype(int)
        else:
            raise ValueError(f"Neither '{TARGET_COL}' nor 'readmitted' column found in dataset")
    else:
        df[TARGET_COL] = df[TARGET_COL].astype(int)

    # Standardize '?' to NaN
    df.replace("?", np.nan, inplace=True)

    # Cast numerical columns
    for col in NUMERICAL_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
        else:
            df[col] = 0

    # Ensure all medication columns exist
    for med in MEDICATION_COLS:
        if med not in df.columns:
            df[med] = "No"
        else:
            df[med] = df[med].fillna("No").astype(str)

    # Ensure other categorical columns exist
    for cat in ["race", "gender", "age", "admission_type_id", "discharge_disposition_id", "admission_source_id", "max_glu_serum", "a1c_result", "change", "diabetes_med"]:
        if cat not in df.columns:
            df[cat] = "Unknown"
        else:
            df[cat] = df[cat].fillna("Unknown").astype(str)

    # Map diagnoses to clinical groups
    for i in (1, 2, 3):
        col = f"diag_{i}"
        grp_col = f"diag_{i}_group"
        if col in df.columns:
            df[grp_col] = df[col].apply(map_icd9_to_group)
        else:
            df[grp_col] = "Missing"

    return df


# ── Pipeline Construction ─────────────────────────────────────────────────────

def build_preprocessing_pipeline() -> ColumnTransformer:
    """Build unified ColumnTransformer for numerical and categorical features."""
    num_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])

    cat_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="constant", fill_value="Unknown")),
        ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", num_pipe, NUMERICAL_COLS),
            ("cat", cat_pipe, CATEGORICAL_COLS),
        ],
        remainder="drop",
    )
    return preprocessor


# ── Empirical Risk Threshold Selection ───────────────────────────────────────

def select_empirical_risk_thresholds(
    y_val: np.ndarray,
    val_probs: np.ndarray,
) -> Dict[str, Any]:
    """
    Select Low / Medium / High risk thresholds from validation set analysis.
    Methodology:
      - Uses validation probability distribution and precision-recall tradeoff.
      - Low cutoff (e.g. 35th percentile or high negative predictive threshold).
      - High cutoff (e.g. 75th percentile / optimal F1 operating point for intervention).
    """
    precisions, recalls, pr_thresholds = precision_recall_curve(y_val, val_probs)

    # Find optimal F1 threshold on validation set
    f1_scores = 2 * (precisions * recalls) / (precisions + recalls + 1e-10)
    best_f1_idx = int(np.argmax(f1_scores))
    opt_f1_thresh = float(pr_thresholds[min(best_f1_idx, len(pr_thresholds) - 1)])

    # Quantiles of predicted probabilities
    q35 = float(np.percentile(val_probs, 35))
    q75 = float(np.percentile(val_probs, 75))

    # Low threshold: separates Low vs Medium risk
    thresh_low = round(min(q35, 0.35), 4)
    # High threshold: separates Medium vs High risk (elevated probability for proactive care)
    thresh_high = round(max(q75, opt_f1_thresh, 0.55), 4)

    # Ensure strict ordering
    if thresh_high <= thresh_low:
        thresh_high = round(thresh_low + 0.20, 4)

    return {
        "threshold_low": thresh_low,
        "threshold_high": thresh_high,
        "validation_optimal_f1_threshold": round(opt_f1_thresh, 4),
        "validation_optimal_f1": round(float(f1_scores[best_f1_idx]), 4),
        "categories": {
            "Low": f"< {thresh_low}",
            "Medium": f"[{thresh_low}, {thresh_high})",
            "High": f">= {thresh_high}",
        },
        "methodology": "Validation probability distribution quantiles & precision-recall F1 optimization.",
        "disclaimer": (
            "IMPORTANT: These risk thresholds are derived empirically from model validation "
            "distributions and statistical trade-offs. They are for operational demonstration "
            "and research purposes only, and DO NOT represent clinical guidelines or medical standards."
        ),
    }


# ── Model Training & Tuning ───────────────────────────────────────────────────

def train_and_tune_models(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_val: pd.DataFrame,
    y_val: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """
    Train and tune Logistic Regression and Random Forest with class_weight='balanced'.
    Evaluates on test set and computes all requested metrics.
    """
    preprocessor = build_preprocessing_pipeline()
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    results: Dict[str, Any] = {}
    fitted_pipelines: Dict[str, Pipeline] = {}

    # ── 1. Logistic Regression Pipeline ───────────────────────────────────────
    print("\n" + "=" * 60)
    print("  [1/2] Training & Tuning Logistic Regression...")
    print("=" * 60)
    t0 = time.perf_counter()

    lr_pipe = Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            random_state=42,
        )),
    ])

    lr_param_grid = {
        "classifier__C": [0.01, 0.1, 1.0, 10.0],
        "classifier__penalty": ["l2"],
        "classifier__solver": ["lbfgs"],
    }

    lr_grid = GridSearchCV(
        estimator=lr_pipe,
        param_grid=lr_param_grid,
        cv=cv,
        scoring="roc_auc",
        n_jobs=-1,
        refit=True,
    )
    lr_grid.fit(X_train, y_train)
    lr_train_time = time.perf_counter() - t0
    best_lr = lr_grid.best_estimator_
    fitted_pipelines["logistic_regression"] = best_lr

    print(f"      Best params: {lr_grid.best_params_}")
    print(f"      Best 5-fold CV ROC-AUC: {lr_grid.best_score_:.4f}")
    print(f"      Tuning & fit time: {lr_train_time:.2f}s")

    # ── 2. Random Forest Pipeline ─────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  [2/2] Training & Tuning Random Forest...")
    print("=" * 60)
    t1 = time.perf_counter()

    rf_pipe = Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", RandomForestClassifier(
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )),
    ])

    rf_param_grid = {
        "classifier__n_estimators": [50, 100],
        "classifier__max_depth": [6, 10, None],
        "classifier__min_samples_split": [2, 5],
    }

    rf_grid = GridSearchCV(
        estimator=rf_pipe,
        param_grid=rf_param_grid,
        cv=cv,
        scoring="roc_auc",
        n_jobs=-1,
        refit=True,
    )
    rf_grid.fit(X_train, y_train)
    rf_train_time = time.perf_counter() - t1
    best_rf = rf_grid.best_estimator_
    fitted_pipelines["random_forest"] = best_rf

    print(f"      Best params: {rf_grid.best_params_}")
    print(f"      Best 5-fold CV ROC-AUC: {rf_grid.best_score_:.4f}")
    print(f"      Tuning & fit time: {rf_train_time:.2f}s")

    # ── 3. Validation Threshold Selection ─────────────────────────────────────
    # Use best candidate based on CV ROC-AUC for threshold derivation
    lead_model = best_rf if rf_grid.best_score_ >= lr_grid.best_score_ else best_lr
    val_probs = lead_model.predict_proba(X_val)[:, 1]
    thresholds_info = select_empirical_risk_thresholds(y_val, val_probs)
    print(f"\n[Thresholds] Empirically selected risk cutoffs:")
    print(f"             Low: < {thresholds_info['threshold_low']}")
    print(f"             Medium: [{thresholds_info['threshold_low']}, {thresholds_info['threshold_high']})")
    print(f"             High: >= {thresholds_info['threshold_high']}")

    # ── 4. Test Set Evaluation ────────────────────────────────────────────────
    metrics_summary: Dict[str, Any] = {}
    confusion_matrices: Dict[str, Any] = {}
    roc_curves: Dict[str, Any] = {}

    model_configs = [
        ("logistic_regression", best_lr, lr_grid.best_params_, lr_grid.best_score_, lr_train_time),
        ("random_forest", best_rf, rf_param_grid, rf_grid.best_score_, rf_train_time),
    ]

    for model_name, model_pipe, params, cv_score, elapsed in model_configs:
        y_pred = model_pipe.predict(X_test)
        y_prob = model_pipe.predict_proba(X_test)[:, 1]

        roc_auc = float(roc_auc_score(y_test, y_prob))
        prec = float(precision_score(y_test, y_pred, zero_division=0))
        rec = float(recall_score(y_test, y_pred, zero_division=0))
        f1 = float(f1_score(y_test, y_pred, zero_division=0))
        acc = float(accuracy_score(y_test, y_pred))

        cm = confusion_matrix(y_test, y_pred)
        tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])

        # ROC Curve points (downsampled to ~50 points for JSON serialization)
        fpr, tpr, roc_thresh = roc_curve(y_test, y_prob)
        step = max(1, len(fpr) // 50)
        clean_thresh = [1.0 if np.isinf(x) else float(x) for x in roc_thresh[::step]]
        roc_data = {
            "fpr": [round(float(x), 4) for x in fpr[::step]],
            "tpr": [round(float(x), 4) for x in tpr[::step]],
            "thresholds": [round(float(x), 4) for x in clean_thresh],
        }
        roc_curves[model_name] = roc_data

        confusion_matrices[model_name] = {
            "matrix": [[tn, fp], [fn, tp]],
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "tp": tp,
            "specificity": round(tn / (tn + fp + 1e-10), 4),
            "sensitivity": round(tp / (tp + fn + 1e-10), 4),
        }

        metrics_summary[model_name] = {
            "model_name": model_name,
            "roc_auc": round(roc_auc, 4),
            "f1_score": round(f1, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "accuracy": round(acc, 4),
            "cv_roc_auc_mean": round(float(cv_score), 4),
            "training_time_seconds": round(elapsed, 2),
            "best_params": params,
        }

    return fitted_pipelines, {
        "models": metrics_summary,
        "thresholds": thresholds_info,
        "test_set_size": len(y_test),
        "test_positive_ratio": round(float(np.mean(y_test)), 4),
    }, {
        "confusion_matrices": confusion_matrices,
        "roc_curves": roc_curves,
        "thresholds": thresholds_info,
    }


# ── Comparison Table Display ──────────────────────────────────────────────────

def print_comparison_table(metrics: Dict[str, Any]) -> None:
    """Print an aligned ASCII comparison table for the trained models."""
    models_data = metrics["models"]
    lr = models_data.get("logistic_regression", {})
    rf = models_data.get("random_forest", {})

    sep = "+" + "-" * 26 + "+" + "-" * 22 + "+" + "-" * 22 + "+"
    header = f"| {'Metric':<24} | {'Logistic Regression':<20} | {'Random Forest':<20} |"

    print("\n" + sep)
    print(header)
    print(sep)

    rows = [
        ("ROC-AUC (Test)", f"{lr.get('roc_auc', 0):.4f}", f"{rf.get('roc_auc', 0):.4f}"),
        ("F1-Score (Test)", f"{lr.get('f1_score', 0):.4f}", f"{rf.get('f1_score', 0):.4f}"),
        ("Recall (Sensitivity)", f"{lr.get('recall', 0):.4f}", f"{rf.get('recall', 0):.4f}"),
        ("Precision", f"{lr.get('precision', 0):.4f}", f"{rf.get('precision', 0):.4f}"),
        ("Accuracy", f"{lr.get('accuracy', 0):.4f}", f"{rf.get('accuracy', 0):.4f}"),
        ("CV ROC-AUC (Mean)", f"{lr.get('cv_roc_auc_mean', 0):.4f}", f"{rf.get('cv_roc_auc_mean', 0):.4f}"),
        ("Training Time", f"{lr.get('training_time_seconds', 0)}s", f"{rf.get('training_time_seconds', 0)}s"),
    ]

    for name, v1, v2 in rows:
        print(f"| {name:<24} | {v1:<20} | {v2:<20} |")

    print(sep + "\n")


# ── Artifact Saving ───────────────────────────────────────────────────────────

def save_all_artifacts(
    pipelines: Dict[str, Pipeline],
    metrics_report: Dict[str, Any],
    eval_details: Dict[str, Any],
    target_dir: Path,
) -> None:
    """Save models, metrics JSON, confusion matrices, ROC points, and thresholds."""
    target_dir.mkdir(parents=True, exist_ok=True)
    ROOT_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    # Determine best model based on test ROC-AUC
    models = metrics_report["models"]
    lr_auc = models["logistic_regression"]["roc_auc"]
    rf_auc = models["random_forest"]["roc_auc"]
    best_key = "random_forest" if rf_auc >= lr_auc else "logistic_regression"
    metrics_report["best_model"] = best_key

    # 1. Save individual model pipelines
    for name, pipe in pipelines.items():
        dest = target_dir / f"{name}.joblib"
        joblib.dump(pipe, dest)
        print(f"[Artifacts] Saved: {dest}")

    # 2. Save best_model.joblib and model.joblib (for API predictor)
    best_pipe = pipelines[best_key]
    joblib.dump(best_pipe, target_dir / "best_model.joblib")
    joblib.dump(best_pipe, target_dir / "model.joblib")
    joblib.dump(best_pipe, ROOT_ARTIFACTS_DIR / "model.joblib")
    print(f"[Artifacts] Saved best model ({best_key}) -> {target_dir / 'best_model.joblib'}")

    # 3. Save JSON reports
    metrics_file = target_dir / "metrics.json"
    with open(metrics_file, "w") as f:
        json.dump(metrics_report, f, indent=2)
    print(f"[Artifacts] Saved: {metrics_file}")

    cm_file = target_dir / "confusion_matrices.json"
    with open(cm_file, "w") as f:
        json.dump(eval_details["confusion_matrices"], f, indent=2)
    print(f"[Artifacts] Saved: {cm_file}")

    roc_file = target_dir / "roc_curves.json"
    with open(roc_file, "w") as f:
        json.dump(eval_details["roc_curves"], f, indent=2)
    print(f"[Artifacts] Saved: {roc_file}")

    thresh_file = target_dir / "thresholds.json"
    with open(thresh_file, "w") as f:
        json.dump(eval_details["thresholds"], f, indent=2)
    print(f"[Artifacts] Saved: {thresh_file}")

    # Mirror to root artifacts dir
    for f_name in ["metrics.json", "confusion_matrices.json", "roc_curves.json", "thresholds.json"]:
        shutil.copy2(target_dir / f_name, ROOT_ARTIFACTS_DIR / f_name)


# ── Main Entrypoint ───────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Train and evaluate readmission risk prediction models.")
    parser.add_argument("--data", type=str, default=None, help="Path to input dataset CSV.")
    parser.add_argument("--artifacts-dir", type=str, default=str(DEFAULT_ARTIFACTS_DIR), help="Path to save artifacts.")
    args = parser.parse_args()

    artifacts_path = Path(args.artifacts_dir)
    data_path = Path(args.data) if args.data else None

    print("\n" + "=" * 70)
    print("  DIABETES 30-DAY READMISSION RISK PREDICTION - TRAINING PIPELINE")
    print("=" * 70)

    # 1. Load data
    df = load_dataset(data_path)
    print(f"[Dataset] Shape: {df.shape}, Positives (<30 days): {df[TARGET_COL].sum():,} ({df[TARGET_COL].mean()*100:.2f}%)")

    # 2. Features and Target split
    X = df[ALL_FEATURE_COLS]
    y = df[TARGET_COL].values

    # Stratified Split: 70% Train, 15% Validation, 15% Test
    X_train_val, X_test, y_train_val, y_test = train_test_split(
        X, y, test_size=0.15, stratify=y, random_state=42
    )
    val_ratio_of_train_val = 0.15 / 0.85
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_val, y_train_val, test_size=val_ratio_of_train_val, stratify=y_train_val, random_state=42
    )

    print(f"[Split] Train: {len(X_train):,}, Validation: {len(X_val):,}, Test: {len(X_test):,}")

    # 3. Train, tune, and evaluate
    pipelines, metrics_report, eval_details = train_and_tune_models(
        X_train, y_train, X_val, y_val, X_test, y_test
    )

    # 4. Save artifacts
    save_all_artifacts(pipelines, metrics_report, eval_details, artifacts_path)

    # 5. Print comparison table
    print_comparison_table(metrics_report)
    print("=== Training completed successfully! ===\n")


if __name__ == "__main__":
    main()
