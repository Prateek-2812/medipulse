#!/usr/bin/env python3
"""
scripts/load_data.py
--------------------
Read the UCI Diabetes 130-US Hospitals CSV and populate all three DB sites.

Fragmentation applied during load
----------------------------------
Vertical  — columns split across sites by column type
Horizontal (Site 1):  admissions → fragment by admission_type_id
  1=Emergency  2=Urgent  3=Elective  else→Other
Horizontal (Site 3):  lab_clinical → fragment by encounter_id range
  < 200 000  → part1
  200 000 – 349 999 → part2
  ≥ 350 000  → part3

Usage:
    python backend/scripts/load_data.py [--csv PATH] [--batch-size N]

    # Default CSV path:  data/raw/diabetic_data.csv  (relative to repo root)
    # Default batch size: 500 rows per INSERT
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg2
import psycopg2.extras

sys.path.insert(0, str(Path(__file__).parent.parent))
from app.core.config import settings

REPO_ROOT = Path(__file__).parent.parent.parent
DEFAULT_CSV = REPO_ROOT / "data" / "raw" / "diabetic_data.csv"

# ── Column renaming (CSV → DB) ────────────────────────────────────────────────
RENAME_MAP = {
    "glyburide-metformin":      "glyburide_metformin",
    "glipizide-metformin":      "glipizide_metformin",
    "glimepiride-pioglitazone": "glimepiride_pioglitazone",
    "metformin-rosiglitazone":  "metformin_rosiglitazone",
    "metformin-pioglitazone":   "metformin_pioglitazone",
    "diabetesMed":              "diabetes_med",
    "A1Cresult":                "a1c_result",
}

# ── Medication columns (DB names) ─────────────────────────────────────────────
MEDICATION_COLS = [
    "metformin", "repaglinide", "nateglinide", "chlorpropamide",
    "glimepiride", "acetohexamide", "glipizide", "glyburide",
    "tolbutamide", "pioglitazone", "rosiglitazone", "acarbose",
    "miglitol", "troglitazone", "tolazamide", "examide",
    "citoglipton", "insulin", "glyburide_metformin",
    "glipizide_metformin", "glimepiride_pioglitazone",
    "metformin_rosiglitazone", "metformin_pioglitazone",
]

# ── Site 1 column sets ────────────────────────────────────────────────────────
PATIENT_COLS   = ["patient_nbr", "race", "gender", "age"]
ADMISSION_COLS = [
    "encounter_id", "patient_nbr", "admission_type_id",
    "discharge_disposition_id", "admission_source_id",
    "time_in_hospital", "number_outpatient", "number_emergency", "number_inpatient",
]

# ── Site 2 column sets ────────────────────────────────────────────────────────
DIAGMED_COLS = (
    ["encounter_id", "diag_1", "diag_2", "diag_3", "number_diagnoses"]
    + MEDICATION_COLS
    + ["change", "diabetes_med"]
)

# ── Site 3 column sets ────────────────────────────────────────────────────────
LAB_COLS = [
    "encounter_id", "num_lab_procedures", "num_procedures",
    "num_medications", "max_glu_serum", "a1c_result",
    "readmitted", "readmitted_30_days",
]


def _raw_dsn(dsn: str) -> str:
    return dsn.replace("postgresql+psycopg2://", "postgresql://")


def get_connections():
    return (
        psycopg2.connect(_raw_dsn(settings.site1_sync_dsn)),
        psycopg2.connect(_raw_dsn(settings.site2_sync_dsn)),
        psycopg2.connect(_raw_dsn(settings.site3_sync_dsn)),
    )


# ── Preprocessing ─────────────────────────────────────────────────────────────
def load_and_clean_csv(csv_path: Path) -> pd.DataFrame:
    print(f"\n[1/5] Reading CSV: {csv_path}")
    df = pd.read_csv(csv_path, low_memory=False)
    print(f"      Raw shape: {df.shape}")

    # Replace '?' sentinel with NaN
    df.replace("?", np.nan, inplace=True)

    # Strip whitespace from string columns
    str_cols = df.select_dtypes(include="object").columns
    df[str_cols] = df[str_cols].apply(lambda c: c.str.strip())

    # Rename columns
    df.rename(columns=RENAME_MAP, inplace=True)

    # Derive binary target
    if "readmitted_30_days" in df.columns:
        df["readmitted_30_days"] = df["readmitted_30_days"].astype(int).astype(bool)
    else:
        df["readmitted_30_days"] = df["readmitted"] == "<30"

    # Cast integer columns (may contain NaN → use Int64 nullable int)
    int_cols = [
        "encounter_id", "patient_nbr",
        "admission_type_id", "discharge_disposition_id", "admission_source_id",
        "time_in_hospital", "number_outpatient", "number_emergency", "number_inpatient",
        "num_lab_procedures", "num_procedures", "num_medications", "number_diagnoses",
    ]
    for col in int_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")

    # De-duplicate patients (keep first encounter per patient_nbr)
    print(f"      Total encounters: {len(df):,}")
    print(f"      Unique patients:  {df['patient_nbr'].nunique():,}")
    print(f"[1/5] CSV loaded and cleaned ✓")
    return df


def _none(val):
    """Convert pandas NA / NaN to Python None for psycopg2."""
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    return val


def _to_py(val):
    """Convert numpy / pandas types to plain Python scalars."""
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        return float(val)
    if isinstance(val, (np.bool_,)):
        return bool(val)
    return _none(val)


def df_to_records(df: pd.DataFrame, cols: list) -> list[tuple]:
    """Convert selected columns of a DataFrame to a list of tuples."""
    sub = df[cols].copy()
    return [
        tuple(_to_py(v) for v in row)
        for row in sub.itertuples(index=False, name=None)
    ]


# ── Batch INSERT helper ────────────────────────────────────────────────────────
def batch_insert(conn, table: str, cols: list, records: list[tuple],
                 batch_size: int = 500, conflict: str = "DO NOTHING") -> int:
    if not records:
        return 0
    placeholders = "(" + ",".join(["%s"] * len(cols)) + ")"
    col_str = "(" + ",".join(cols) + ")"
    sql = f"INSERT INTO {table} {col_str} VALUES {placeholders} ON CONFLICT {conflict}"
    inserted = 0
    cur = conn.cursor()
    for i in range(0, len(records), batch_size):
        batch = records[i : i + batch_size]
        psycopg2.extras.execute_batch(cur, sql, batch, page_size=batch_size)
        inserted += len(batch)
    conn.commit()
    cur.close()
    return inserted


# ── Site 1 loader ─────────────────────────────────────────────────────────────
def load_site1(conn, df: pd.DataFrame, batch_size: int):
    print("\n[2/5] Loading Site 1 — Patient & Admission …")

    # Patients (unique per patient_nbr)
    patients_df = df[PATIENT_COLS].drop_duplicates(subset=["patient_nbr"])
    recs = df_to_records(patients_df, PATIENT_COLS)
    n = batch_insert(conn, "patients", PATIENT_COLS, recs, batch_size)
    print(f"      patients: {n:,} rows inserted")

    # Admission fragments
    adm_df = df[ADMISSION_COLS].copy()
    fragments = {
        1: ("admissions_emergency", adm_df[adm_df["admission_type_id"] == 1]),
        2: ("admissions_urgent",    adm_df[adm_df["admission_type_id"] == 2]),
        3: ("admissions_elective",  adm_df[adm_df["admission_type_id"] == 3]),
        0: ("admissions_other",     adm_df[~adm_df["admission_type_id"].isin([1, 2, 3])]),
    }

    total_adm = 0
    for key, (table, frag) in fragments.items():
        recs = df_to_records(frag, ADMISSION_COLS)
        n = batch_insert(conn, table, ADMISSION_COLS, recs, batch_size)
        print(f"      {table}: {n:,} rows")
        total_adm += n

    print(f"      Total admissions: {total_adm:,} ✓")


# ── Site 2 loader ─────────────────────────────────────────────────────────────
def load_site2(conn, df: pd.DataFrame, batch_size: int):
    print("\n[3/5] Loading Site 2 — Diagnosis & Medication …")
    recs = df_to_records(df, DIAGMED_COLS)
    n = batch_insert(conn, "diagnoses_medications", DIAGMED_COLS, recs, batch_size)
    print(f"      diagnoses_medications: {n:,} rows inserted ✓")


# ── Site 3 loader ─────────────────────────────────────────────────────────────
def load_site3(conn, df: pd.DataFrame, batch_size: int):
    print("\n[4/5] Loading Site 3 — Laboratory & Clinical …")
    lab_df = df[LAB_COLS].copy()

    part1 = lab_df[lab_df["encounter_id"] < 200_000]
    part2 = lab_df[(lab_df["encounter_id"] >= 200_000) & (lab_df["encounter_id"] < 350_000)]
    part3 = lab_df[lab_df["encounter_id"] >= 350_000]

    for table, frag in [
        ("lab_clinical_part1", part1),
        ("lab_clinical_part2", part2),
        ("lab_clinical_part3", part3),
    ]:
        recs = df_to_records(frag, LAB_COLS)
        n = batch_insert(conn, table, LAB_COLS, recs, batch_size)
        print(f"      {table}: {n:,} rows")

    print(f"      Total lab rows: {len(lab_df):,} ✓")


# ── Summary ───────────────────────────────────────────────────────────────────
def print_summary(conn1, conn2, conn3):
    print("\n[5/5] Row-count summary")

    def count(conn, table):
        cur = conn.cursor()
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        n = cur.fetchone()[0]
        cur.close()
        return n

    site1_tables = [
        "patients", "admissions_emergency", "admissions_urgent",
        "admissions_elective", "admissions_other",
    ]
    site2_tables = ["diagnoses_medications"]
    site3_tables = ["lab_clinical_part1", "lab_clinical_part2", "lab_clinical_part3"]

    print("\n  Site 1:")
    for t in site1_tables:
        print(f"    {t:<30} {count(conn1, t):>8,}")

    print("\n  Site 2:")
    for t in site2_tables:
        print(f"    {t:<30} {count(conn2, t):>8,}")

    print("\n  Site 3:")
    for t in site3_tables:
        print(f"    {t:<30} {count(conn3, t):>8,}")


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Load UCI diabetes CSV into all 3 DB sites.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV,
                        help=f"Path to diabetic_data.csv (default: {DEFAULT_CSV})")
    parser.add_argument("--batch-size", type=int, default=500,
                        help="Rows per INSERT batch (default: 500)")
    args = parser.parse_args()

    csv_to_use = args.csv
    fallback_csv = REPO_ROOT / "data" / "processed" / "unified_diabetic_data.csv"
    if not csv_to_use.exists():
        if fallback_csv.exists():
            print(f"ℹ  Raw CSV not found at {csv_to_use}; using processed dataset: {fallback_csv}")
            csv_to_use = fallback_csv
        else:
            print(f"\n✗  Neither {csv_to_use} nor {fallback_csv} found.")
            print("   Please provide a CSV path or run backend/ml/train.py to generate data.")
            sys.exit(1)

    t0 = time.time()
    df = load_and_clean_csv(csv_to_use)
    conn1, conn2, conn3 = get_connections()

    try:
        load_site1(conn1, df, args.batch_size)
        load_site2(conn2, df, args.batch_size)
        load_site3(conn3, df, args.batch_size)
        print_summary(conn1, conn2, conn3)
    finally:
        conn1.close()
        conn2.close()
        conn3.close()

    elapsed = time.time() - t0
    print(f"\n✓  All data loaded in {elapsed:.1f}s\n")


if __name__ == "__main__":
    main()
