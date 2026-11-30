#!/usr/bin/env python3
"""
scripts/create_schemas.py
--------------------------
Apply DDL to all three PostgreSQL sites in the correct order:
  1. Site 1 — site1_schema.sql
  2. Site 2 — site2_schema.sql
  3. Site 3 — site3_schema.sql

Uses psycopg2 (sync) so this script can be run standalone before the
async API is started.

Usage:
    # From repo root (with .env present or env vars exported):
    python backend/scripts/create_schemas.py

    # Force drop + recreate (USE WITH CAUTION — deletes all data):
    python backend/scripts/create_schemas.py --reset
"""

import argparse
import sys
from pathlib import Path

# Allow running from the repo root
sys.path.insert(0, str(Path(__file__).parent.parent))

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

from app.core.config import settings

DDL_DIR = Path(__file__).parent / "ddl"

SITES = [
    ("Site 1 — Patient & Admission",    settings.site1_sync_dsn, "site1_schema.sql"),
    ("Site 2 — Diagnosis & Medication", settings.site2_sync_dsn, "site2_schema.sql"),
    ("Site 3 — Laboratory & Clinical",  settings.site3_sync_dsn, "site3_schema.sql"),
]

# Tables to drop (in dependency order) when --reset is used
RESET_STATEMENTS = {
    "site1_schema.sql": [
        "DROP VIEW  IF EXISTS admissions_view CASCADE",
        "DROP TABLE IF EXISTS admissions_emergency CASCADE",
        "DROP TABLE IF EXISTS admissions_urgent    CASCADE",
        "DROP TABLE IF EXISTS admissions_elective  CASCADE",
        "DROP TABLE IF EXISTS admissions_other     CASCADE",
        "DROP TABLE IF EXISTS admissions           CASCADE",
        "DROP TABLE IF EXISTS patients             CASCADE",
        "DROP TABLE IF EXISTS admission_type_lookup CASCADE",
        "DROP TABLE IF EXISTS discharge_disposition_lookup CASCADE",
        "DROP TABLE IF EXISTS admission_source_lookup CASCADE",
    ],
    "site2_schema.sql": [
        "DROP TABLE IF EXISTS diagnoses_medications              CASCADE",
        "DROP TABLE IF EXISTS replicated_patients               CASCADE",
        "DROP TABLE IF EXISTS replicated_admission_type_lookup  CASCADE",
    ],
    "site3_schema.sql": [
        "DROP VIEW  IF EXISTS lab_clinical_view                 CASCADE",
        "DROP TABLE IF EXISTS lab_clinical_part1                CASCADE",
        "DROP TABLE IF EXISTS lab_clinical_part2                CASCADE",
        "DROP TABLE IF EXISTS lab_clinical_part3                CASCADE",
        "DROP TABLE IF EXISTS lab_clinical                      CASCADE",
        "DROP TABLE IF EXISTS replicated_admission_type_lookup  CASCADE",
    ],
}


def _raw_dsn(dsn: str) -> str:
    """Convert a SQLAlchemy DSN to a plain libpq DSN for psycopg2."""
    return dsn.replace("postgresql+psycopg2://", "postgresql://")


def apply_ddl(name: str, dsn: str, sql_file: str, reset: bool) -> None:
    print(f"\n{'='*60}")
    print(f"  {name}")
    print(f"{'='*60}")

    raw = _raw_dsn(dsn)
    conn = psycopg2.connect(raw)
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()

    # Optional reset
    if reset:
        print("  ⚠  --reset: dropping existing objects …")
        for stmt in RESET_STATEMENTS.get(sql_file, []):
            print(f"    {stmt.split()[0:3]}")
            cur.execute(stmt)

    # Apply DDL
    sql_path = DDL_DIR / sql_file
    print(f"  Applying {sql_path.name} …")
    cur.execute(sql_path.read_text())
    print("  ✓  Done")

    cur.close()
    conn.close()


def main():
    parser = argparse.ArgumentParser(description="Create / recreate all DB schemas.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop existing tables before re-creating (destroys all data).",
    )
    args = parser.parse_args()

    if args.reset:
        confirm = input(
            "\n⚠  WARNING: --reset will DROP ALL TABLES and lose all data.\n"
            "   Type 'yes' to continue: "
        )
        if confirm.strip().lower() != "yes":
            print("Aborted.")
            sys.exit(0)

    errors = []
    for name, dsn, sql_file in SITES:
        try:
            apply_ddl(name, dsn, sql_file, args.reset)
        except Exception as exc:
            print(f"  ✗  ERROR: {exc}")
            errors.append((name, exc))

    print(f"\n{'='*60}")
    if errors:
        print(f"  {len(errors)} site(s) failed:")
        for name, exc in errors:
            print(f"    • {name}: {exc}")
        sys.exit(1)
    else:
        print("  All schemas created successfully ✓")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
