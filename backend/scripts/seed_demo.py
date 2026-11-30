#!/usr/bin/env python3
"""
scripts/seed_demo.py
--------------------
Unified Seed & Demo Initialization Script for the Distributed DBMS & Readmission Risk Platform.

Orchestrates the entire database and ML environment setup in one step:
  1. Verifies connectivity to all three distributed PostgreSQL sites (with retries).
  2. Applies DDL schemas to Site 1, Site 2, and Site 3 (tables, views, indexes, lookups).
  3. Seeds default authentication accounts (admin and healthcare_user) into Site 1.
  4. Populates datasets across all sites using the unified diabetic dataset with
     horizontal fragmentation (Site 1 & Site 3) and vertical fragmentation (Site 2).
  5. Synchronizes read-only replicas across Site 2 and Site 3.
  6. Verifies / trains ML model artifacts (Random Forest & Logistic Regression with SHAP).
  7. Prints a full verification summary with row counts and login credentials.

Usage:
    python backend/scripts/seed_demo.py [--reset] [--wait-timeout SECONDS]
"""

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

# Allow importing app modules from backend root
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

from app.core.config import settings
from app.core.database import AsyncSessionSite1, engine_site1
from app.core.security import get_password_hash
from app.db.base import BaseSite1
from app.db.site1_models import User
from scripts.create_schemas import SITES, apply_ddl
from scripts.load_data import (
    DEFAULT_CSV,
    get_connections,
    load_and_clean_csv,
    load_site1,
    load_site2,
    load_site3,
    print_summary,
)
from scripts.sync_replicas import sync_admission_type_lookup, sync_patients


def _raw_dsn(dsn: str) -> str:
    return dsn.replace("postgresql+psycopg2://", "postgresql://")


def wait_for_databases(timeout_seconds: int = 60) -> bool:
    """Poll all three PostgreSQL sites until they accept connections or timeout expires."""
    print("=" * 70)
    print(" [Step 1/6] Waiting for Distributed Database Sites to become ready...")
    print(f" Target Site 1: {settings.site1_db_host}:{settings.site1_db_port} ({settings.site1_db_name})")
    print(f" Target Site 2: {settings.site2_db_host}:{settings.site2_db_port} ({settings.site2_db_name})")
    print(f" Target Site 3: {settings.site3_db_host}:{settings.site3_db_port} ({settings.site3_db_name})")
    print("=" * 70)

    start = time.time()
    targets = [
        ("Site 1", settings.site1_sync_dsn),
        ("Site 2", settings.site2_sync_dsn),
        ("Site 3", settings.site3_sync_dsn),
    ]

    for name, dsn in targets:
        connected = False
        while time.time() - start < timeout_seconds:
            try:
                conn = psycopg2.connect(_raw_dsn(dsn), connect_timeout=3)
                conn.close()
                connected = True
                print(f"  ✓ {name} is reachable and accepting connections.")
                break
            except Exception:
                time.sleep(2)
        if not connected:
            print(f"  ✗ {name} failed to respond within {timeout_seconds}s timeout.")
            return False

    return True


def setup_schemas(reset: bool = False):
    """Apply DDL schemas to Site 1, Site 2, and Site 3."""
    print("\n" + "=" * 70)
    print(" [Step 2/6] Applying DDL Schemas across Distributed Sites...")
    print("=" * 70)
    for name, dsn, sql_file in SITES:
        apply_ddl(name, dsn, sql_file, reset=reset)
    print("  ✓ All DDL schemas applied successfully.")


async def seed_auth_users():
    """Seed administrator and healthcare professional accounts into Site 1."""
    print("\n" + "=" * 70)
    print(" [Step 3/6] Seeding System Users into Site 1 Auth Table...")
    print("=" * 70)

    # Ensure users and audit_logs tables exist
    async with engine_site1.begin() as conn:
        await conn.run_sync(BaseSite1.metadata.create_all)

    default_users = [
        {
            "username": os.environ.get("ADMIN_USERNAME", "admin"),
            "email": os.environ.get("ADMIN_EMAIL", "admin@hospital.org"),
            "full_name": "System Administrator",
            "password": os.environ.get("ADMIN_PASSWORD", "AdminPass123!"),
            "role": "admin",
        },
        {
            "username": os.environ.get("DOCTOR_USERNAME", "doctor"),
            "email": os.environ.get("DOCTOR_EMAIL", "doctor@hospital.org"),
            "full_name": "Dr. Sarah Chen, MD",
            "password": os.environ.get("DOCTOR_PASSWORD", "DoctorPass123!"),
            "role": "healthcare_user",
        },
    ]

    from sqlalchemy import select

    async with AsyncSessionSite1() as session:
        for udata in default_users:
            stmt = select(User).where(User.username == udata["username"])
            res = await session.execute(stmt)
            user = res.scalars().first()

            if user is None:
                new_user = User(
                    username=udata["username"],
                    email=udata["email"],
                    full_name=udata["full_name"],
                    hashed_password=get_password_hash(udata["password"]),
                    role=udata["role"],
                    is_active=True,
                )
                session.add(new_user)
                await session.commit()
                print(f"  [CREATED] User '{udata['username']}' (role: {udata['role']})")
            else:
                user.email = udata["email"]
                user.full_name = udata["full_name"]
                user.hashed_password = get_password_hash(udata["password"])
                user.role = udata["role"]
                user.is_active = True
                await session.commit()
                print(f"  [UPDATED] User '{udata['username']}' (role: {udata['role']})")

    print("  ✓ Authentication accounts ready.")


def populate_distributed_data(batch_size: int = 500):
    """Load and distribute encounter dataset across Site 1, Site 2, and Site 3."""
    print("\n" + "=" * 70)
    print(" [Step 4/6] Populating Fragmented Datasets across Distributed Sites...")
    print("=" * 70)

    csv_path = DEFAULT_CSV
    fallback_csv = REPO_ROOT / "data" / "processed" / "unified_diabetic_data.csv"

    if not csv_path.exists():
        if fallback_csv.exists():
            print(f"  ℹ Raw CSV not found at {csv_path}; using processed dataset: {fallback_csv}")
            csv_path = fallback_csv
        else:
            print("  ℹ Generating dataset via synthetic pipeline...")
            from ml.train import generate_synthetic_dataset
            fallback_csv.parent.mkdir(parents=True, exist_ok=True)
            df_synth = generate_synthetic_dataset(n_samples=6000)
            df_synth.to_csv(fallback_csv, index=False)
            csv_path = fallback_csv

    df = load_and_clean_csv(csv_path)
    conn1, conn2, conn3 = get_connections()

    try:
        load_site1(conn1, df, batch_size)
        load_site2(conn2, df, batch_size)
        load_site3(conn3, df, batch_size)
        print_summary(conn1, conn2, conn3)
    finally:
        conn1.close()
        conn2.close()
        conn3.close()

    print("  ✓ Multi-site data loading complete.")


def synchronize_all_replicas():
    """Synchronize read-only replicas from Site 1 to Site 2 and Site 3."""
    print("\n" + "=" * 70)
    print(" [Step 5/6] Synchronizing Read-Only Replicas across Sites...")
    print("=" * 70)

    conn1 = psycopg2.connect(_raw_dsn(settings.site1_sync_dsn))
    conn2 = psycopg2.connect(_raw_dsn(settings.site2_sync_dsn))
    conn3 = psycopg2.connect(_raw_dsn(settings.site3_sync_dsn))

    try:
        print("  Replicating to Site 2:")
        sync_admission_type_lookup(conn1, conn2, "Site 2")
        sync_patients(conn1, conn2)

        print("  Replicating to Site 3:")
        sync_admission_type_lookup(conn1, conn3, "Site 3")
    finally:
        conn1.close()
        conn2.close()
        conn3.close()

    print("  ✓ Replicas synchronized.")


def ensure_ml_artifacts():
    """Verify ML model artifacts exist or train them if missing."""
    print("\n" + "=" * 70)
    print(" [Step 6/6] Verifying Machine Learning Model Artifacts...")
    print("=" * 70)

    artifacts_dirs = [
        REPO_ROOT / "ml_artifacts",
        BACKEND_DIR / "ml" / "artifacts",
    ]
    model_file = REPO_ROOT / "ml_artifacts" / "model.joblib"
    metrics_file = REPO_ROOT / "ml_artifacts" / "metrics.json"

    if model_file.exists() and metrics_file.exists():
        print(f"  ✓ Found existing trained models and metrics at {REPO_ROOT / 'ml_artifacts'}.")
        # Ensure mirrored to backend/ml/artifacts
        mirror_dir = BACKEND_DIR / "ml" / "artifacts"
        mirror_dir.mkdir(parents=True, exist_ok=True)
        import shutil
        for f in (REPO_ROOT / "ml_artifacts").glob("*.*"):
            if not (mirror_dir / f.name).exists():
                shutil.copy2(f, mirror_dir / f.name)
        return

    print("  ℹ Model artifacts not found. Initiating ML training pipeline...")
    from ml.train import run_pipeline
    run_pipeline(sample_size=6000)
    print("  ✓ Models trained, evaluated, and saved.")


def print_completion_banner():
    banner = f"""
{"="*70}
  🚀 DEMO ENVIRONMENT INITIALIZED SUCCESSFULLY!
{"="*70}

  Distributed Architecture Overview:
    • Site 1 (Port {settings.site1_db_port}): Patient Demographics, Horizontal Admissions
                                (Emergency, Urgent, Elective, Other), Users & Audit Log
    • Site 2 (Port {settings.site2_db_port}): Diagnoses & 23 Antidiabetic Medications (Vertical)
                                + Replicated Patients & Lookups
    • Site 3 (Port {settings.site3_db_port}): Laboratory & Clinical Results, Range Partitions
                                (< 200k, 200k-350k, >= 350k)

  Default System Accounts:
    ┌───────────────────────┬──────────┬─────────────────┬──────────────────────┐
    │ Role                  │ Username │ Password        │ Capabilities         │
    ├───────────────────────┼──────────┼─────────────────┼──────────────────────┤
    │ Administrator         │ admin    │ AdminPass123!   │ Full DDBMS, Users,   │
    │                       │          │                 │ 2PC, Consistency, ML │
    │ Healthcare User       │ doctor   │ DoctorPass123!  │ Search Encounters,   │
    │                       │          │                 │ Risk AI, SHAP XAI    │
    └───────────────────────┴──────────┴─────────────────┴──────────────────────┘

  Services & Endpoints:
    • FastAPI Swagger UI:   http://localhost:{settings.backend_port}/docs
    • Frontend Dashboard:   http://localhost:5173
    • Healthcheck:          http://localhost:{settings.backend_port}/health

{"="*70}
"""
    print(banner)


def main():
    parser = argparse.ArgumentParser(description="Initialize database schemas, seed users, load data, and verify ML artifacts.")
    parser.add_argument("--reset", action="store_true", help="Drop existing tables before recreating schemas.")
    parser.add_argument("--timeout", type=int, default=60, help="Max seconds to wait for database sites to become available.")
    args = parser.parse_args()

    t_start = time.time()

    # Step 1: Wait for DB sites
    if not wait_for_databases(timeout_seconds=args.timeout):
        print("\n✗ Aborting: One or more database sites are not accessible.")
        print("  Ensure docker containers are running with: docker compose up -d\n")
        sys.exit(1)

    # Step 2: DDL Schemas
    setup_schemas(reset=args.reset)

    # Step 3: Seed users
    asyncio.run(seed_auth_users())

    # Step 4: Populate data
    populate_distributed_data()

    # Step 5: Sync replicas
    synchronize_all_replicas()

    # Step 6: ML artifacts
    ensure_ml_artifacts()

    # Completion Banner
    print_completion_banner()
    print(f"Total Initialization Time: {time.time() - t_start:.1f}s\n")


if __name__ == "__main__":
    main()
