#!/usr/bin/env python3
"""
scripts/check_connections.py
-----------------------------
Quick smoke-test: verify all three PostgreSQL sites are reachable.
Run with:  python scripts/check_connections.py

Uses the SYNC psycopg2 driver so it works without an async event loop.
"""

import sys
from pathlib import Path

# Allow running from the repo root without installing the package
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, text
from app.core.config import settings


def check(name: str, dsn: str) -> bool:
    print(f"  Checking {name} ... ", end="", flush=True)
    try:
        engine = create_engine(dsn, pool_pre_ping=True)
        with engine.connect() as conn:
            result = conn.execute(text("SELECT current_database(), version()"))
            db, ver = result.one()
        print(f"OK  (db={db})")
        engine.dispose()
        return True
    except Exception as exc:
        print(f"FAILED\n    {exc}")
        return False


if __name__ == "__main__":
    print("\n=== Distributed DB connectivity check ===\n")
    results = [
        check("Site 1 — Patient & Admission", settings.site1_sync_dsn),
        check("Site 2 — Diagnosis & Medication", settings.site2_sync_dsn),
        check("Site 3 — Laboratory & Clinical", settings.site3_sync_dsn),
    ]
    print()
    if all(results):
        print("All sites reachable ✓\n")
        sys.exit(0)
    else:
        print("One or more sites unreachable ✗\n")
        sys.exit(1)
