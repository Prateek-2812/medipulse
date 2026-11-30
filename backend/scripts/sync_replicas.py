#!/usr/bin/env python3
"""
scripts/sync_replicas.py
------------------------
Synchronise replicated tables from the source site (Site 1) to the
replica sites (Site 2 and Site 3).

Replication strategy: full replace (TRUNCATE + INSERT).
This is acceptable for small, slowly-changing lookup tables and for the
patient-demographics snapshot used by Site 2.

Tables replicated
-----------------
  admission_type_lookup  (Site 1)  →  replicated_admission_type_lookup  (Site 2)
  admission_type_lookup  (Site 1)  →  replicated_admission_type_lookup  (Site 3)
  patients               (Site 1)  →  replicated_patients                (Site 2)

Usage:
    python backend/scripts/sync_replicas.py

    # Only sync a specific target:
    python backend/scripts/sync_replicas.py --target site2
    python backend/scripts/sync_replicas.py --target site3
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import psycopg2.extras

sys.path.insert(0, str(Path(__file__).parent.parent))
from app.core.config import settings


def _raw_dsn(dsn: str) -> str:
    return dsn.replace("postgresql+psycopg2://", "postgresql://")


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


# ─── Sync helpers ─────────────────────────────────────────────────────────────

def fetch_all(conn, sql: str, params=None) -> list[tuple]:
    cur = conn.cursor()
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    return rows


def truncate_and_insert(
    conn_dest,
    dest_table: str,
    dest_cols: list[str],
    rows: list[tuple],
    extra_cols: dict | None = None,
) -> int:
    """
    TRUNCATE dest_table then bulk-insert rows.
    extra_cols: {col_name: value} appended to every row (e.g. replicated_at).
    """
    if extra_cols:
        extra_vals = tuple(extra_cols.values())
        rows = [r + extra_vals for r in rows]
        all_cols = dest_cols + list(extra_cols.keys())
    else:
        all_cols = dest_cols

    cur = conn_dest.cursor()
    cur.execute(f"TRUNCATE TABLE {dest_table} RESTART IDENTITY CASCADE")

    if rows:
        placeholders = "(" + ",".join(["%s"] * len(all_cols)) + ")"
        col_str = "(" + ",".join(all_cols) + ")"
        sql = f"INSERT INTO {dest_table} {col_str} VALUES {placeholders}"
        psycopg2.extras.execute_batch(cur, sql, rows, page_size=500)

    conn_dest.commit()
    cur.close()
    return len(rows)


# ─── Individual sync tasks ────────────────────────────────────────────────────

def sync_admission_type_lookup(conn_src, conn_dest, site_name: str) -> None:
    """Replicate admission_type_lookup → replicated_admission_type_lookup."""
    print(f"\n  ─ admission_type_lookup → {site_name}:replicated_admission_type_lookup")
    rows = fetch_all(conn_src, "SELECT id, description FROM admission_type_lookup ORDER BY id")
    n = truncate_and_insert(
        conn_dest,
        dest_table="replicated_admission_type_lookup",
        dest_cols=["id", "description"],
        rows=rows,
        extra_cols={"replicated_at": _now_utc()},
    )
    print(f"    {n} rows synced ✓")


def sync_patients(conn_src, conn_dest) -> None:
    """Replicate patients demographics → Site 2 replicated_patients."""
    print("\n  ─ patients → Site 2:replicated_patients")
    rows = fetch_all(
        conn_src,
        "SELECT patient_nbr, race, gender, age FROM patients ORDER BY patient_nbr",
    )
    n = truncate_and_insert(
        conn_dest,
        dest_table="replicated_patients",
        dest_cols=["patient_nbr", "race", "gender", "age"],
        rows=rows,
        extra_cols={"replicated_at": _now_utc()},
    )
    print(f"    {n} rows synced ✓")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Sync replica tables across DB sites.")
    parser.add_argument(
        "--target",
        choices=["site2", "site3", "all"],
        default="all",
        help="Which destination site to sync (default: all)",
    )
    args = parser.parse_args()

    ts = _now_utc()
    print(f"\n=== Replica sync  [{ts}] ===")

    conn1 = psycopg2.connect(_raw_dsn(settings.site1_sync_dsn))
    conn2 = psycopg2.connect(_raw_dsn(settings.site2_sync_dsn)) if args.target in ("site2", "all") else None
    conn3 = psycopg2.connect(_raw_dsn(settings.site3_sync_dsn)) if args.target in ("site3", "all") else None

    try:
        if conn2:
            print("\n[→ Site 2]")
            sync_admission_type_lookup(conn1, conn2, "Site 2")
            sync_patients(conn1, conn2)

        if conn3:
            print("\n[→ Site 3]")
            sync_admission_type_lookup(conn1, conn3, "Site 3")

    finally:
        conn1.close()
        if conn2:
            conn2.close()
        if conn3:
            conn3.close()

    print("\n=== Sync complete ✓ ===\n")


if __name__ == "__main__":
    main()
