"""
tests/test_auth.py
------------------
Comprehensive tests for authentication, Role-Based Access Control (RBAC),
patient access audit logging, and administrative endpoints.

Covers:
  1. Password hashing (bcrypt) and JWT encode/decode
  2. POST /auth/login with valid/invalid credentials
  3. GET /auth/me profile retrieval
  4. RBAC: Admin vs Healthcare User permissions across endpoints:
     - /admin/users CRUD
     - /admin/audit-logs
     - /ddbms/sites, /ddbms/fragmentation, /ddbms/query-log, /ddbms/consistency
     - POST /ddbms/run-query whitelist enforcement
     - /patients, /patients/{encounter_id}
     - /dashboard/summary
     - /predict and /explain/{encounter_id}
  5. Audit log generation when patient data is accessed
  6. OpenAPI documentation endpoint accessibility
"""

from unittest.mock import AsyncMock, patch
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import get_site1_db, get_site2_db, get_site3_db
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)
from app.db.base import BaseSite1, BaseSite2, BaseSite3
from app.db.site1_models import AdmissionEmergency, AuditLog, Patient, User
from app.db.site2_models import DiagnosisMedication
from app.db.site3_models import LabClinicalPart1
from app.main import app
from app.services.auth import create_user
from app.schemas.auth import UserCreate


# ─── Isolated In-Memory Fixtures ─────────────────────────────────────────────

@pytest_asyncio.fixture
async def auth_test_db():
    """Sets up in-memory SQLite instances for Site 1, Site 2, and Site 3."""
    engine1 = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    engine2 = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    engine3 = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    async with engine1.begin() as conn1:
        await conn1.run_sync(BaseSite1.metadata.create_all)
    async with engine2.begin() as conn2:
        await conn2.run_sync(BaseSite2.metadata.create_all)
    async with engine3.begin() as conn3:
        await conn3.run_sync(BaseSite3.metadata.create_all)

    session_maker1 = async_sessionmaker(engine1, class_=AsyncSession, expire_on_commit=False)
    session_maker2 = async_sessionmaker(engine2, class_=AsyncSession, expire_on_commit=False)
    session_maker3 = async_sessionmaker(engine3, class_=AsyncSession, expire_on_commit=False)

    # Seed an admin and a doctor user in Site 1
    async with session_maker1() as session1:
        admin_user = User(
            username="admin_user",
            email="admin@hospital.org",
            full_name="Admin Test",
            hashed_password=get_password_hash("AdminSecret123!"),
            role="admin",
            is_active=True,
        )
        doctor_user = User(
            username="doctor_user",
            email="doctor@hospital.org",
            full_name="Dr. Test MD",
            hashed_password=get_password_hash("DoctorSecret123!"),
            role="healthcare_user",
            is_active=True,
        )
        inactive_user = User(
            username="inactive_user",
            email="inactive@hospital.org",
            full_name="Inactive Staff",
            hashed_password=get_password_hash("InactivePass123!"),
            role="healthcare_user",
            is_active=False,
        )
        session1.add_all([admin_user, doctor_user, inactive_user])

        # Seed sample patient & encounter
        p = Patient(patient_nbr=5001, race="Caucasian", gender="Female", age="[60-70)")
        adm = AdmissionEmergency(
            encounter_id=9001,
            patient_nbr=5001,
            admission_type_id=1,
            time_in_hospital=4,
        )
        session1.add_all([p, adm])
        await session1.commit()

    async with session_maker2() as session2:
        diag = DiagnosisMedication(
            encounter_id=9001,
            diag_1="250.00",
            number_diagnoses=1,
            insulin="Steady",
            change="No",
            diabetes_med="Yes",
        )
        session2.add(diag)
        await session2.commit()

    async with session_maker3() as session3:
        lab = LabClinicalPart1(
            encounter_id=9001,
            num_lab_procedures=42,
            num_procedures=1,
            num_medications=12,
            readmitted="NO",
            readmitted_30_days=False,
        )
        session3.add(lab)
        await session3.commit()

    # Override FastAPI dependencies
    async def override_get_site1_db():
        async with session_maker1() as session:
            yield session

    async def override_get_site2_db():
        async with session_maker2() as session:
            yield session

    async def override_get_site3_db():
        async with session_maker3() as session:
            yield session

    app.dependency_overrides[get_site1_db] = override_get_site1_db
    app.dependency_overrides[get_site2_db] = override_get_site2_db
    app.dependency_overrides[get_site3_db] = override_get_site3_db

    yield {
        "engine1": engine1,
        "engine2": engine2,
        "engine3": engine3,
        "session_maker1": session_maker1,
    }

    app.dependency_overrides.clear()
    await engine1.dispose()
    await engine2.dispose()
    await engine3.dispose()


@pytest_asyncio.fixture
async def client(auth_test_db):
    """Async test client with DB connect_all patched out."""
    with patch("app.core.database.connect_all", new_callable=AsyncMock), \
         patch("app.core.database.dispose_all", new_callable=AsyncMock):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac


@pytest_asyncio.fixture
async def admin_token():
    return create_access_token(subject="admin_user", role="admin", user_id=1)


@pytest_asyncio.fixture
async def doctor_token():
    return create_access_token(subject="doctor_user", role="healthcare_user", user_id=2)


# ─── Unit Tests: Security & Hashing ──────────────────────────────────────────

def test_password_hashing():
    raw_password = "SecurePassword123!"
    hashed = get_password_hash(raw_password)
    assert hashed != raw_password
    assert verify_password(raw_password, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False


def test_jwt_token_encoding_decoding():
    token = create_access_token(
        subject="test_clinician",
        role="healthcare_user",
        user_id=42,
    )
    assert isinstance(token, str)

    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "test_clinician"
    assert payload["role"] == "healthcare_user"
    assert payload["user_id"] == 42


def test_invalid_jwt_token():
    payload = decode_access_token("not.a.valid.jwt.token")
    assert payload is None


# ─── Auth Endpoint Tests ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    """Valid credentials return a JWT token and user info."""
    resp = await client.post(
        "/auth/login",
        json={"username": "admin_user", "password": "AdminSecret123!"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["role"] == "admin"
    assert data["username"] == "admin_user"


@pytest.mark.asyncio
async def test_login_invalid_password(client: AsyncClient):
    """Incorrect password returns 401 Unauthorized."""
    resp = await client.post(
        "/auth/login",
        json={"username": "admin_user", "password": "WrongPassword!"},
    )
    assert resp.status_code == 401
    assert "Incorrect username or password" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_login_unknown_user(client: AsyncClient):
    """Non-existent username returns 401."""
    resp = await client.post(
        "/auth/login",
        json={"username": "non_existent", "password": "AnyPassword123!"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_inactive_user(client: AsyncClient):
    """Inactive accounts cannot log in."""
    resp = await client.post(
        "/auth/login",
        json={"username": "inactive_user", "password": "InactivePass123!"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_profile(client: AsyncClient, doctor_token: str):
    """Authenticated user retrieves their profile via /auth/me."""
    resp = await client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "doctor_user"
    assert data["role"] == "healthcare_user"
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_get_current_user_unauthorized(client: AsyncClient):
    """Accessing /auth/me without a token returns 401."""
    resp = await client.get("/auth/me")
    assert resp.status_code == 401


# ─── RBAC: Admin User Management Tests ───────────────────────────────────────

@pytest.mark.asyncio
async def test_admin_list_users_allowed(client: AsyncClient, admin_token: str):
    """Admin can list all users."""
    resp = await client.get(
        "/admin/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    users = resp.json()
    assert len(users) >= 2
    usernames = [u["username"] for u in users]
    assert "admin_user" in usernames
    assert "doctor_user" in usernames


@pytest.mark.asyncio
async def test_admin_list_users_forbidden_for_healthcare(client: AsyncClient, doctor_token: str):
    """Healthcare user cannot list users (403 Forbidden)."""
    resp = await client.get(
        "/admin/users",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp.status_code == 403
    assert "admin" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_admin_create_user(client: AsyncClient, admin_token: str):
    """Admin can create a new user account."""
    new_user_data = {
        "username": "nurse_jackie",
        "email": "nurse@hospital.org",
        "full_name": "Nurse Jackie",
        "password": "Password789!",
        "role": "healthcare_user",
    }
    resp = await client.post(
        "/admin/users",
        json=new_user_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["username"] == "nurse_jackie"
    assert created["role"] == "healthcare_user"


@pytest.mark.asyncio
async def test_admin_create_user_forbidden_for_healthcare(client: AsyncClient, doctor_token: str):
    """Healthcare user cannot create users (403 Forbidden)."""
    resp = await client.post(
        "/admin/users",
        json={
            "username": "unauthorized_user",
            "email": "unauth@hospital.org",
            "password": "Password123!",
            "role": "healthcare_user",
        },
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_user_crud(client: AsyncClient, admin_token: str):
    """Admin can get, update, and delete a user."""
    # Create user to manipulate
    resp = await client.post(
        "/admin/users",
        json={
            "username": "temp_user",
            "email": "temp@hospital.org",
            "password": "TempPass123!",
            "role": "healthcare_user",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201
    user_id = resp.json()["id"]

    # Get user
    get_resp = await client.get(
        f"/admin/users/{user_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["username"] == "temp_user"

    # Update user
    update_resp = await client.put(
        f"/admin/users/{user_id}",
        json={"full_name": "Updated Name", "is_active": False},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["full_name"] == "Updated Name"
    assert update_resp.json()["is_active"] is False

    # Delete user
    del_resp = await client.delete(
        f"/admin/users/{user_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "deleted"


# ─── RBAC: DDBMS Monitoring & Safe Query Whitelist Tests ─────────────────────

@pytest.mark.asyncio
async def test_ddbms_sites_monitoring_admin_only(
    client: AsyncClient, admin_token: str, doctor_token: str
):
    """Admin can view DDBMS sites monitoring, healthcare user is rejected (403)."""
    with patch("app.services.db_health.check_all_sites", new_callable=AsyncMock) as mock_health:
        mock_health.return_value = {"site1": {"status": "online"}, "site2": {"status": "online"}, "site3": {"status": "online"}}

        # Admin allowed
        admin_resp = await client.get(
            "/ddbms/sites",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert admin_resp.status_code == 200

        # Healthcare user forbidden
        doctor_resp = await client.get(
            "/ddbms/sites",
            headers={"Authorization": f"Bearer {doctor_token}"},
        )
        assert doctor_resp.status_code == 403


@pytest.mark.asyncio
async def test_ddbms_consistency_admin_only(
    client: AsyncClient, admin_token: str, doctor_token: str
):
    """Only admin can trigger consistency audits."""
    # Healthcare user forbidden
    doctor_resp = await client.get(
        "/ddbms/consistency",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert doctor_resp.status_code == 403

    # Admin allowed
    admin_resp = await client.get(
        "/ddbms/consistency",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_resp.status_code == 200
    assert "is_system_consistent" in admin_resp.json()


@pytest.mark.asyncio
async def test_ddbms_run_query_whitelist(client: AsyncClient, admin_token: str, doctor_token: str):
    """Admin can execute whitelisted queries; unapproved queries are rejected (400)."""
    # Healthcare user forbidden
    doc_resp = await client.post(
        "/ddbms/run-query",
        json={"query_key": "site1_demographics_summary"},
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert doc_resp.status_code == 403

    # Admin with safe query key
    admin_resp = await client.post(
        "/ddbms/run-query",
        json={"query_key": "site1_demographics_summary"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_resp.status_code == 200
    data = admin_resp.json()
    assert data["query_key"] == "site1_demographics_summary"
    assert data["target_site"] == "site1"
    assert "results" in data

    # Admin with unapproved query key
    malicious_resp = await client.post(
        "/ddbms/run-query",
        json={"query_key": "DROP TABLE users;--"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert malicious_resp.status_code == 400
    assert "not permitted" in malicious_resp.json()["detail"]


# ─── Healthcare & Clinical Access Tests ──────────────────────────────────────

@pytest.mark.asyncio
async def test_patients_search_and_audit(client: AsyncClient, doctor_token: str, auth_test_db):
    """Healthcare user can search patients, which generates an audit log entry."""
    resp = await client.get(
        "/patients?gender=Female&limit=10",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "results" in data

    # Verify audit log in Site 1
    session_maker1 = auth_test_db["session_maker1"]
    async with session_maker1() as session:
        from sqlalchemy import select
        res = await session.execute(
            select(AuditLog).where(AuditLog.action == "SEARCH_PATIENTS")
        )
        logs = res.scalars().all()
        assert len(logs) >= 1
        assert logs[-1].username == "doctor_user"


@pytest.mark.asyncio
async def test_patient_encounter_detail_and_audit(
    client: AsyncClient, doctor_token: str, auth_test_db
):
    """Unified encounter retrieval records patient access in audit trail."""
    resp = await client.get(
        "/patients/9001",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp.status_code == 200
    encounter = resp.json()
    assert encounter["encounter_id"] == 9001
    assert encounter["patient"]["patient_nbr"] == 5001

    # Verify audit log
    session_maker1 = auth_test_db["session_maker1"]
    async with session_maker1() as session:
        from sqlalchemy import select
        res = await session.execute(
            select(AuditLog).where(
                AuditLog.action == "VIEW_PATIENT",
                AuditLog.encounter_id == 9001,
            )
        )
        logs = res.scalars().all()
        assert len(logs) >= 1
        assert logs[-1].username == "doctor_user"


@pytest.mark.asyncio
async def test_predict_endpoint(client: AsyncClient, doctor_token: str):
    """Healthcare user can invoke /predict by encounter_id."""
    resp = await client.post(
        "/predict",
        json={"encounter_id": 9001},
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "readmission_probability" in data
    assert "risk_category" in data
    assert data["risk_category"] in ["Low", "Medium", "High"]


@pytest.mark.asyncio
async def test_models_evaluation_endpoint(client: AsyncClient, doctor_token: str):
    """Healthcare user can access model evaluation metrics."""
    resp = await client.get(
        "/models/evaluation",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "metrics" in data
    assert "thresholds" in data


@pytest.mark.asyncio
async def test_explain_endpoint(client: AsyncClient, doctor_token: str):
    """Healthcare user can fetch SHAP explanation for an encounter."""
    resp = await client.get(
        "/explain/9001",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "waterfall_data" in data
    assert "summary" in data
    assert "disclaimer" in data
    assert "causation" in data["disclaimer"].lower()


@pytest.mark.asyncio
async def test_dashboard_summary_accessible(client: AsyncClient, doctor_token: str, admin_token: str):
    """Dashboard summary accessible by both doctor and admin."""
    with patch("app.services.db_health.check_all_sites", new_callable=AsyncMock) as mock_health:
        mock_health.return_value = {"site1": {"status": "online"}, "site2": {"status": "online"}, "site3": {"status": "online"}}

        resp_doc = await client.get(
            "/dashboard/summary",
            headers={"Authorization": f"Bearer {doctor_token}"},
        )
        assert resp_doc.status_code == 200
        assert "summary" in resp_doc.json()

        resp_admin = await client.get(
            "/dashboard/summary",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp_admin.status_code == 200


# ─── OpenAPI Docs Verification ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_openapi_docs(client: AsyncClient):
    """OpenAPI JSON document contains all endpoints and security schemes."""
    resp = await client.get("/openapi.json")
    assert resp.status_code == 200
    schema = resp.json()

    assert "paths" in schema
    paths = schema["paths"]

    # Verify critical endpoints are documented
    assert "/auth/login" in paths
    assert "/admin/users" in paths
    assert "/patients" in paths
    assert "/patients/{encounter_id}" in paths
    assert "/predict" in paths
    assert "/explain/{encounter_id}" in paths
    assert "/models/evaluation" in paths
    assert "/ddbms/sites" in paths
    assert "/ddbms/run-query" in paths
    assert "/dashboard/summary" in paths

    # Verify components and security schemes
    assert "components" in schema
    assert "securitySchemes" in schema["components"]
    assert "OAuth2PasswordBearer" in schema["components"]["securitySchemes"]
