"""
app/services/db_health.py
--------------------------
Service to check connectivity and gather metadata from each DB site.
Useful for the Distributed DB Monitoring dashboard page.
"""

from sqlalchemy import text

from app.core.database import engine_site1, engine_site2, engine_site3


SITE_ENGINES = {
    "site1": engine_site1,
    "site2": engine_site2,
    "site3": engine_site3,
}

SITE_LABELS = {
    "site1": "Site 1 — Patient & Admission",
    "site2": "Site 2 — Diagnosis & Medication",
    "site3": "Site 3 — Laboratory & Clinical",
}


async def check_site(site_key: str) -> dict:
    """Return connection status and DB version for a single site."""
    engine = SITE_ENGINES[site_key]
    try:
        async with engine.connect() as conn:
            row = await conn.execute(text("SELECT version()"))
            version = row.scalar()
        return {
            "site": site_key,
            "label": SITE_LABELS[site_key],
            "status": "online",
            "db_version": version,
        }
    except Exception as exc:
        return {
            "site": site_key,
            "label": SITE_LABELS[site_key],
            "status": "offline",
            "error": str(exc),
        }


async def check_all_sites() -> list[dict]:
    """Check all three sites concurrently."""
    import asyncio

    return await asyncio.gather(*[check_site(k) for k in SITE_ENGINES])
