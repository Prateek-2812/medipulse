"""
app/core/database.py
--------------------
SQLAlchemy async engines and session factories for all three DB sites.

Usage (in routers / services):
    from app.core.database import get_site1_db, get_site2_db, get_site3_db

    async def my_endpoint(db1: AsyncSession = Depends(get_site1_db)):
        result = await db1.execute(...)
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


from app.core.config import settings

# ─── Engines ──────────────────────────────────────────────────────────────────
# echo=True in development so every SQL statement is logged.
_echo = settings.environment == "development"

engine_site1 = create_async_engine(
    settings.site1_async_dsn,
    echo=_echo,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

engine_site2 = create_async_engine(
    settings.site2_async_dsn,
    echo=_echo,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

engine_site3 = create_async_engine(
    settings.site3_async_dsn,
    echo=_echo,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

# ─── Session factories ────────────────────────────────────────────────────────
AsyncSessionSite1 = async_sessionmaker(
    engine_site1, class_=AsyncSession, expire_on_commit=False
)
AsyncSessionSite2 = async_sessionmaker(
    engine_site2, class_=AsyncSession, expire_on_commit=False
)
AsyncSessionSite3 = async_sessionmaker(
    engine_site3, class_=AsyncSession, expire_on_commit=False
)


# ─── FastAPI dependency helpers ───────────────────────────────────────────────
async def get_site1_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async session connected to Site 1 (Patient & Admission)."""
    async with AsyncSessionSite1() as session:
        yield session


async def get_site2_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async session connected to Site 2 (Diagnosis & Medication)."""
    async with AsyncSessionSite2() as session:
        yield session


async def get_site3_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async session connected to Site 3 (Laboratory & Clinical)."""
    async with AsyncSessionSite3() as session:
        yield session


# ─── Declarative bases ────────────────────────────────────────────────────────
# Each site has its own isolated DeclarativeBase defined in app/db/base.py.
# Import from there:
#   from app.db.base import BaseSite1, BaseSite2, BaseSite3


# ─── Startup / shutdown helpers ───────────────────────────────────────────────
async def connect_all() -> None:
    """Verify connectivity to all three sites during app startup."""
    from sqlalchemy import text

    for name, engine in [
        ("Site 1", engine_site1),
        ("Site 2", engine_site2),
        ("Site 3", engine_site3),
    ]:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        print(f"[DB] Connected to {name}")


async def dispose_all() -> None:
    """Dispose all engine connection pools on shutdown."""
    await engine_site1.dispose()
    await engine_site2.dispose()
    await engine_site3.dispose()
