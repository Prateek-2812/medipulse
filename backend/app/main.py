"""
app/main.py
-----------
FastAPI application entry point.

Registers:
  - Startup / shutdown lifecycle hooks (DB connectivity checks)
  - CORS middleware
  - All routers (feature routers added here as they are built)
  - A /health endpoint for Docker health-checks and quick smoke tests
"""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.core.config import settings
from app.core.database import connect_all, dispose_all, engine_site1
from app.db.base import BaseSite1
import app.db.site1_models  # Register User and AuditLog models

# ─── Routers ──────────────────────────────────────────────────────────────────
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.dashboard import router as dashboard_router
from app.routers.ddbms import router as ddbms_router
from app.routers.distributed import router as distributed_router
from app.routers.patients import router as patients_router
from app.routers.prediction import router as prediction_router
from app.routers.xai import router as xai_router

logger = logging.getLogger("uvicorn.error")


# ─── Lifespan ─────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run on startup → yield → run on shutdown."""
    # Verify DB connectivity and ensure Site 1 auth & audit tables exist
    try:
        await connect_all()
        async with engine_site1.begin() as conn:
            await conn.run_sync(BaseSite1.metadata.create_all)
        logger.info("[DB] Site 1 auth & audit tables verified.")
    except Exception as exc:
        logger.warning(f"[DB Warning] Could not connect or initialize DB tables on startup: {exc}")

    yield

    try:
        await dispose_all()
    except Exception as exc:
        logger.warning(f"[DB Warning] Error disposing connections: {exc}")


# ─── App instance ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="Diabetes Readmission Risk & DDBMS API",
    description=(
        "Distributed DBMS and AI-powered 30-day readmission risk prediction system. "
        "Features JWT authentication, Role-Based Access Control (Admin and Healthcare User), "
        "reconstructed distributed patient records, 2PC transactions, Explainable AI (SHAP), "
        "and real-time DDBMS consistency and query monitoring."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# ─── CORS ──────────────────────────────────────────────────────────────────────
# Allow frontend origins in dev and configured origins in prod
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.environment == "development" else ["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Include Routers (Direct root endpoints) ──────────────────────────────────
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(patients_router)
app.include_router(dashboard_router)
app.include_router(ddbms_router)
app.include_router(prediction_router)
app.include_router(xai_router)
app.include_router(distributed_router)

# ─── Also include with /api prefix for API clients / frontend ─────────────────
app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(patients_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(ddbms_router, prefix="/api")
app.include_router(prediction_router, prefix="/api")
app.include_router(xai_router, prefix="/api")
app.include_router(distributed_router, prefix="/api")

# Convenience docs redirects
@app.get("/api/docs", include_in_schema=False)
async def api_docs_redirect():
    return RedirectResponse(url="/docs")


@app.get("/api/openapi.json", include_in_schema=False)
async def api_openapi_redirect():
    return RedirectResponse(url="/openapi.json")


# ─── Health check ─────────────────────────────────────────────────────────────
@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"], include_in_schema=False)
async def health_check():
    return {
        "status": "ok",
        "service": "Diabetes Readmission Risk API",
        "version": "1.0.0",
        "environment": settings.environment,
    }

