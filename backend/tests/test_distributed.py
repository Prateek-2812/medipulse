"""
tests/test_distributed.py
--------------------------
Comprehensive unit and integration tests for distributed DBMS services:
  - Distributed queries (unified encounter join across 3 sites)
  - Multi-site filtered search with semi-join reduction
  - Two-Phase Commit (2PC) atomic transactions (create and update)
  - Simulated site failure triggering atomic rollback (verifying zero partial writes)
  - Consistency checks (record count verification, orphan encounter detection)
  - Replica sync audits (lookup tables and patient demographics)
  - Query logger verification
  - FastAPI API layer endpoint tests
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import BaseSite1, BaseSite2, BaseSite3
from app.db.site1_models import (
    AdmissionElective,
    AdmissionEmergency,
    AdmissionOther,
    AdmissionTypeLookup,
    AdmissionUrgent,
    Patient,
)
from app.db.site2_models import (
    DiagnosisMedication,
    ReplicatedAdmissionTypeLookup as Site2ReplicatedLookup,
    ReplicatedPatient,
)
from app.db.site3_models import (
    LabClinicalPart1,
    LabClinicalPart2,
    LabClinicalPart3,
    ReplicatedAdmissionTypeLookup as Site3ReplicatedLookup,
)
from app.main import app
from app.services.distributed import (
    QueryLogger,
    TransactionStatus,
    check_encounter_presence,
    check_record_counts,
    check_replica_sync,
    check_single_encounter_presence,
    clear_query_logs,
    create_encounter_2pc,
    get_query_logs,
    get_query_metrics,
    get_unified_encounter,
    query_logger,
    run_full_consistency_audit,
    search_distributed_encounters,
    update_encounter_2pc,
)


# ─── Test Database Fixtures (Isolated In-Memory SQLite per Site) ─────────────

@pytest_asyncio.fixture
async def site_databases():
    """Create independent in-memory databases and tables for all three sites."""
    engine1 = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    engine2 = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    engine3 = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    async with engine1.begin() as conn1:
        await conn1.run_sync(BaseSite1.metadata.create_all)
    async with engine2.begin() as conn2:
        await conn2.run_sync(BaseSite2.metadata.create_all)
    async with engine3.begin() as conn3:
        await conn3.run_sync(BaseSite3.metadata.create_all)

    sessionmaker1 = async_sessionmaker(engine1, class_=AsyncSession, expire_on_commit=False)
    sessionmaker2 = async_sessionmaker(engine2, class_=AsyncSession, expire_on_commit=False)
    sessionmaker3 = async_sessionmaker(engine3, class_=AsyncSession, expire_on_commit=False)

    async with sessionmaker1() as db1, sessionmaker2() as db2, sessionmaker3() as db3:
        # Seed standard lookup data
        db1.add_all([
            AdmissionTypeLookup(id=1, description="Emergency"),
            AdmissionTypeLookup(id=2, description="Urgent"),
            AdmissionTypeLookup(id=3, description="Elective"),
            AdmissionTypeLookup(id=4, description="Newborn"),
        ])
        db2.add_all([
            Site2ReplicatedLookup(id=1, description="Emergency"),
            Site2ReplicatedLookup(id=2, description="Urgent"),
            Site2ReplicatedLookup(id=3, description="Elective"),
            Site2ReplicatedLookup(id=4, description="Newborn"),
        ])
        db3.add_all([
            Site3ReplicatedLookup(id=1, description="Emergency"),
            Site3ReplicatedLookup(id=2, description="Urgent"),
            Site3ReplicatedLookup(id=3, description="Elective"),
            Site3ReplicatedLookup(id=4, description="Newborn"),
        ])
        await db1.commit()
        await db2.commit()
        await db3.commit()

        yield db1, db2, db3

    await engine1.dispose()
    await engine2.dispose()
    await engine3.dispose()


@pytest_asyncio.fixture(autouse=True)
async def reset_query_logger():
    """Clear query logger before and after each test."""
    await clear_query_logs()
    yield
    await clear_query_logs()


# ─── Query Logger Tests ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_query_logger_operations():
    """Verify in-memory query logger records, filters, aggregates, and clears logs."""
    logger_inst = QueryLogger(max_entries=10)

    # Log 3 sample queries
    await logger_inst.log(
        operation="get_unified_encounter",
        sites_hit=["site1", "site2", "site3"],
        execution_time_ms=12.5,
        rows_returned=1,
        status="SUCCESS",
    )
    await logger_inst.log(
        operation="search_distributed_encounters",
        sites_hit=["site1", "site2"],
        execution_time_ms=25.0,
        rows_returned=5,
        status="SUCCESS",
    )
    await logger_inst.log(
        operation="2pc_transaction",
        sites_hit=["site1", "site2", "site3"],
        execution_time_ms=5.0,
        rows_returned=0,
        status="ERROR",
        error_message="Simulated abort",
    )

    logs = await logger_inst.get_logs()
    assert len(logs) == 3

    # Filter by site
    site3_logs = await logger_inst.get_logs(site="site3")
    assert len(site3_logs) == 2

    # Filter by status
    error_logs = await logger_inst.get_logs(status="ERROR")
    assert len(error_logs) == 1
    assert error_logs[0]["error_message"] == "Simulated abort"

    # Metrics
    metrics = await logger_inst.get_metrics()
    assert metrics["total_queries"] == 3
    assert metrics["successful_queries"] == 2
    assert metrics["failed_queries"] == 1
    assert metrics["site_hit_counts"]["site1"] == 3
    assert metrics["site_hit_counts"]["site2"] == 3
    assert metrics["site_hit_counts"]["site3"] == 2

    # Clear
    cleared = await logger_inst.clear()
    assert cleared == 3
    assert len(await logger_inst.get_logs()) == 0


# ─── Two-Phase Commit: Successful Atomic Creation & Unified Query ────────────

@pytest.mark.asyncio
async def test_create_encounter_2pc_and_unified_query(site_databases):
    """
    Test atomic encounter creation across all 3 sites with 2PC,
    followed by distributed join reconstruction.
    """
    db1, db2, db3 = site_databases

    encounter_data = {
        "encounter_id": 101001,
        "patient_nbr": 5001,
        "race": "Caucasian",
        "gender": "Female",
        "age": "[60-70)",
        "admission_type_id": 1,  # Emergency -> admissions_emergency
        "discharge_disposition_id": 1,
        "admission_source_id": 7,
        "time_in_hospital": 4,
        "number_outpatient": 0,
        "number_emergency": 1,
        "number_inpatient": 0,
        "diag_1": "250.01",
        "diag_2": "401",
        "diag_3": "272",
        "number_diagnoses": 3,
        "change": "Ch",
        "diabetes_med": "Yes",
        "medications": {
            "metformin": "Steady",
            "insulin": "Up",
        },
        "num_lab_procedures": 42,
        "num_procedures": 1,
        "num_medications": 16,
        "max_glu_serum": "None",
        "a1c_result": ">8",
        "readmitted": "<30",
        "readmitted_30_days": True,
    }

    # 1. Execute 2PC Create
    tx_result = await create_encounter_2pc(db1, db2, db3, encounter_data)
    assert tx_result.success is True
    assert tx_result.status == TransactionStatus.COMMITTED
    assert tx_result.participant_votes == {
        "site1": "VOTE_COMMIT",
        "site2": "VOTE_COMMIT",
        "site3": "VOTE_COMMIT",
    }

    # 2. Reconstruct Unified Encounter
    unified = await get_unified_encounter(db1, db2, db3, 101001)
    assert unified is not None
    assert unified["encounter_id"] == 101001
    assert unified["is_complete"] is True
    assert set(unified["sites_present"]) == {"site1", "site2", "site3"}

    # Validate Site 1 data
    assert unified["patient"]["patient_nbr"] == 5001
    assert unified["patient"]["race"] == "Caucasian"
    assert unified["admission"]["admission_type_id"] == 1
    assert unified["admission"]["admission_type_desc"] == "Emergency"
    assert unified["admission"]["fragment"] == "admissions_emergency"
    assert unified["admission"]["time_in_hospital"] == 4

    # Validate Site 2 data
    assert unified["diagnosis"]["diag_1"] == "250.01"
    assert unified["medications"]["metformin"] == "Steady"
    assert unified["medications"]["insulin"] == "Up"
    assert unified["clinical_flags"]["change"] == "Ch"

    # Validate Site 3 data
    assert unified["lab"]["num_lab_procedures"] == 42
    assert unified["lab"]["a1c_result"] == ">8"
    assert unified["lab"]["readmitted"] == "<30"
    assert unified["lab"]["readmitted_30_days"] is True
    assert unified["lab"]["fragment"] == "lab_clinical_part1"

    # 3. Check query logger captured the distributed query
    logs = await get_query_logs()
    assert any(log["operation"] == "get_unified_encounter" for log in logs)


# ─── Two-Phase Commit: Simulated Failure and Rollback Tests ───────────────────

@pytest.mark.asyncio
async def test_2pc_simulated_failure_site2_triggers_rollback(site_databases):
    """
    Inject a simulated failure at Site 2 during Phase 1 (Prepare).
    Verify coordinator catches the failure, aborts, and executes rollback on all sites,
    guaranteeing that no partial data exists on Site 1, Site 2, or Site 3.
    """
    db1, db2, db3 = site_databases

    encounter_data = {
        "encounter_id": 102002,
        "patient_nbr": 6002,
        "race": "AfricanAmerican",
        "gender": "Male",
        "age": "[40-50)",
        "admission_type_id": 2,  # Urgent
        "time_in_hospital": 2,
        "diag_1": "414",
        "number_diagnoses": 1,
        "change": "No",
        "diabetes_med": "No",
        "num_lab_procedures": 25,
        "num_procedures": 0,
        "num_medications": 5,
        "readmitted": "NO",
        "readmitted_30_days": False,
    }

    # Execute 2PC with simulated failure at Site 2
    tx_result = await create_encounter_2pc(
        db1, db2, db3, encounter_data, simulate_failure_at_site="site2"
    )

    # Coordinator must report ROLLED_BACK
    assert tx_result.success is False
    assert tx_result.status == TransactionStatus.ROLLED_BACK
    assert tx_result.participant_votes["site2"] == "VOTE_ABORT"
    assert "Simulated failure at 'site2'" in tx_result.error

    # CRITICAL ATOMICITY CHECK: No partial record committed to Site 1, Site 2, or Site 3!
    adm_s1 = await db1.get(AdmissionUrgent, 102002)
    assert adm_s1 is None, "Site 1 must not contain the admission after rollback"

    patient_s1 = await db1.get(Patient, 6002)
    assert patient_s1 is None, "Site 1 must not contain the new patient after rollback"

    diag_s2 = await db2.get(DiagnosisMedication, 102002)
    assert diag_s2 is None, "Site 2 must not contain diagnoses after rollback"

    rep_patient_s2 = await db2.get(ReplicatedPatient, 6002)
    assert rep_patient_s2 is None, "Site 2 must not contain replicated patient after rollback"

    lab_s3 = await db3.get(LabClinicalPart1, 102002)
    assert lab_s3 is None, "Site 3 must not contain lab data after rollback"

    # Unified get must return None
    unified = await get_unified_encounter(db1, db2, db3, 102002)
    assert unified is None


@pytest.mark.asyncio
async def test_2pc_simulated_failure_site3_triggers_rollback(site_databases):
    """
    Inject a simulated failure at Site 3 during Phase 1 (Prepare).
    Verify Site 1 and Site 2 are fully rolled back.
    """
    db1, db2, db3 = site_databases

    encounter_data = {
        "encounter_id": 103003,
        "patient_nbr": 7003,
        "admission_type_id": 3,  # Elective
        "time_in_hospital": 1,
        "diag_1": "428",
        "number_diagnoses": 1,
        "readmitted": "NO",
    }

    tx_result = await create_encounter_2pc(
        db1, db2, db3, encounter_data, simulate_failure_at_site="site3"
    )

    assert tx_result.success is False
    assert tx_result.status == TransactionStatus.ROLLED_BACK
    assert tx_result.participant_votes["site3"] == "VOTE_ABORT"

    # Verify no leaked rows on any site
    assert await db1.get(AdmissionElective, 103003) is None
    assert await db1.get(Patient, 7003) is None
    assert await db2.get(DiagnosisMedication, 103003) is None
    assert await db3.get(LabClinicalPart1, 103003) is None


# ─── Two-Phase Commit: Update Encounter & Rollback ────────────────────────────

@pytest.mark.asyncio
async def test_2pc_update_encounter_success_and_rollback(site_databases):
    """Test multi-site update under 2PC and verify rollback on simulated failure."""
    db1, db2, db3 = site_databases

    # 1. Create base encounter
    init_data = {
        "encounter_id": 104004,
        "patient_nbr": 8004,
        "admission_type_id": 1,
        "time_in_hospital": 3,
        "diag_1": "250",
        "number_diagnoses": 1,
        "num_lab_procedures": 30,
        "readmitted": "NO",
        "readmitted_30_days": False,
    }
    create_res = await create_encounter_2pc(db1, db2, db3, init_data)
    assert create_res.success is True

    # 2. Successful atomic update across all sites
    update_data = {
        "time_in_hospital": 8,
        "diag_1": "250.02",
        "insulin": "Steady",
        "num_lab_procedures": 75,
        "readmitted": "<30",
        "readmitted_30_days": True,
    }
    update_res = await update_encounter_2pc(db1, db2, db3, 104004, update_data)
    assert update_res.success is True
    assert update_res.status == TransactionStatus.COMMITTED

    # Verify updated values
    unified = await get_unified_encounter(db1, db2, db3, 104004)
    assert unified["admission"]["time_in_hospital"] == 8
    assert unified["diagnosis"]["diag_1"] == "250.02"
    assert unified["medications"]["insulin"] == "Steady"
    assert unified["lab"]["num_lab_procedures"] == 75
    assert unified["lab"]["readmitted"] == "<30"

    # 3. Failed atomic update with simulated failure at Site 1
    bad_update = {
        "time_in_hospital": 99,
        "diag_1": "999.99",
        "num_lab_procedures": 999,
    }
    fail_res = await update_encounter_2pc(
        db1, db2, db3, 104004, bad_update, simulate_failure_at_site="site1"
    )
    assert fail_res.success is False
    assert fail_res.status == TransactionStatus.ROLLED_BACK

    # Values must remain the previous uncorrupted values!
    unchanged = await get_unified_encounter(db1, db2, db3, 104004)
    assert unchanged["admission"]["time_in_hospital"] == 8
    assert unchanged["diagnosis"]["diag_1"] == "250.02"
    assert unchanged["lab"]["num_lab_procedures"] == 75


# ─── Distributed Filtered Search ──────────────────────────────────────────────

@pytest.mark.asyncio
async def test_search_distributed_encounters(site_databases):
    """Test multi-site distributed search with semi-join reduction and predicate push-down."""
    db1, db2, db3 = site_databases

    # Seed 3 distinct encounters
    encounters = [
        {
            "encounter_id": 110001,
            "patient_nbr": 9001,
            "race": "Caucasian",
            "gender": "Female",
            "age": "[50-60)",
            "admission_type_id": 1,
            "time_in_hospital": 3,
            "diag_1": "250.01",
            "number_diagnoses": 2,
            "insulin": "Up",
            "num_lab_procedures": 40,
            "readmitted": "<30",
            "readmitted_30_days": True,
        },
        {
            "encounter_id": 110002,
            "patient_nbr": 9002,
            "race": "AfricanAmerican",
            "gender": "Male",
            "age": "[70-80)",
            "admission_type_id": 2,
            "time_in_hospital": 6,
            "diag_1": "414",
            "number_diagnoses": 1,
            "insulin": "No",
            "num_lab_procedures": 15,
            "readmitted": "NO",
            "readmitted_30_days": False,
        },
        {
            "encounter_id": 110003,
            "patient_nbr": 9003,
            "race": "Caucasian",
            "gender": "Male",
            "age": "[50-60)",
            "admission_type_id": 1,
            "time_in_hospital": 2,
            "diag_1": "428",
            "number_diagnoses": 3,
            "insulin": "Steady",
            "num_lab_procedures": 60,
            "readmitted": ">30",
            "readmitted_30_days": False,
        },
    ]

    for enc in encounters:
        res = await create_encounter_2pc(db1, db2, db3, enc)
        assert res.success is True

    # 1. Filter on Site 1 only: age_bracket="[50-60)"
    res1 = await search_distributed_encounters(db1, db2, db3, age_bracket="[50-60)")
    assert res1["total_matches"] == 2
    matched_eids = {r["encounter_id"] for r in res1["results"]}
    assert matched_eids == {110001, 110003}

    # 2. Filter on Site 2 only: diag_1="414"
    res2 = await search_distributed_encounters(db1, db2, db3, diag_1="414")
    assert res2["total_matches"] == 1
    assert res2["results"][0]["encounter_id"] == 110002

    # 3. Filter on Site 3 only: readmitted="<30"
    res3 = await search_distributed_encounters(db1, db2, db3, readmitted="<30")
    assert res3["total_matches"] == 1
    assert res3["results"][0]["encounter_id"] == 110001

    # 4. Cross-Site Distributed Semi-Join: Site 1 (age "[50-60)") + Site 2 (insulin "Up") + Site 3 (readmitted "<30")
    res_cross = await search_distributed_encounters(
        db1, db2, db3,
        age_bracket="[50-60)",
        insulin="Up",
        readmitted="<30",
    )
    assert res_cross["total_matches"] == 1
    assert res_cross["results"][0]["encounter_id"] == 110001

    # 5. Pagination test
    res_page = await search_distributed_encounters(
        db1, db2, db3, age_bracket="[50-60)", limit=1, offset=0
    )
    assert res_page["total_matches"] == 2
    assert len(res_page["results"]) == 1


# ─── Consistency Checks ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_consistency_checks_record_counts(site_databases):
    """Verify consistency checks on record counts across fragments and sites."""
    db1, db2, db3 = site_databases

    # Add 2 synchronized encounters
    for eid in (120001, 120002):
        await create_encounter_2pc(db1, db2, db3, {
            "encounter_id": eid,
            "patient_nbr": eid,
            "admission_type_id": 1,
            "time_in_hospital": 1,
            "diag_1": "250",
            "number_diagnoses": 1,
            "readmitted": "NO",
        })

    counts = await check_record_counts(db1, db2, db3)
    assert counts["is_consistent"] is True
    assert counts["encounter_totals"]["site1_admissions"] == 2
    assert counts["encounter_totals"]["site2_diagnoses_medications"] == 2
    assert counts["encounter_totals"]["site3_lab_clinical"] == 2

    # Inject an uncoordinated row into Site 1
    db1.add(AdmissionEmergency(
        encounter_id=999999,
        patient_nbr=120001,
        admission_type_id=1,
        time_in_hospital=2,
    ))
    await db1.commit()

    inconsistent_counts = await check_record_counts(db1, db2, db3)
    assert inconsistent_counts["is_consistent"] is False
    assert len(inconsistent_counts["discrepancies"]) > 0


@pytest.mark.asyncio
async def test_encounter_presence_and_orphan_detection(site_databases):
    """Test detection of orphan encounters missing from one or more sites."""
    db1, db2, db3 = site_databases

    # Coordinated encounter
    await create_encounter_2pc(db1, db2, db3, {
        "encounter_id": 130001,
        "patient_nbr": 130001,
        "admission_type_id": 1,
        "time_in_hospital": 2,
        "diag_1": "250",
        "number_diagnoses": 1,
        "readmitted": "NO",
    })

    # Uncoordinated encounter on Site 2 only
    db2.add(DiagnosisMedication(
        encounter_id=888888,
        diag_1="401",
        number_diagnoses=1,
        change="No",
        diabetes_med="No",
    ))
    await db2.commit()

    presence = await check_encounter_presence(db1, db2, db3)
    assert presence["is_consistent"] is False
    assert 888888 in presence["missing_encounters"]["missing_in_site1"]
    assert 888888 in presence["missing_encounters"]["missing_in_site3"]

    # Single encounter presence check
    single_valid = await check_single_encounter_presence(db1, db2, db3, 130001)
    assert single_valid["is_consistent"] is True
    assert single_valid["site1"]["present"] is True
    assert single_valid["site2"]["present"] is True
    assert single_valid["site3"]["present"] is True

    single_orphan = await check_single_encounter_presence(db1, db2, db3, 888888)
    assert single_orphan["is_consistent"] is False
    assert single_orphan["site1"]["present"] is False
    assert single_orphan["site2"]["present"] is True
    assert single_orphan["site3"]["present"] is False


# ─── Replica Synchronization Checks ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_replica_sync_checks(site_databases):
    """Test replica audit verifying lookup tables and patient demographics."""
    db1, db2, db3 = site_databases

    sync_status = await check_replica_sync(db1, db2, db3)
    assert sync_status["is_in_sync"] is True
    assert sync_status["admission_type_lookup"]["is_synced"] is True

    # Introduce drift in Site 1 lookup table
    db1.add(AdmissionTypeLookup(id=99, description="Custom Drift Type"))
    await db1.commit()

    drift_status = await check_replica_sync(db1, db2, db3)
    assert drift_status["is_in_sync"] is False
    assert 99 in drift_status["admission_type_lookup"]["missing_in_site2"]
    assert 99 in drift_status["admission_type_lookup"]["missing_in_site3"]


@pytest.mark.asyncio
async def test_run_full_consistency_audit(site_databases):
    """Test full aggregated consistency audit."""
    db1, db2, db3 = site_databases

    audit = await run_full_consistency_audit(db1, db2, db3)
    assert audit["status"] in ("HEALTHY", "INCONSISTENT")
    assert "record_counts" in audit
    assert "encounter_presence" in audit
    assert "replica_sync" in audit


# ─── FastAPI Router Endpoint Tests ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_api_distributed_endpoints(site_databases):
    """Test FastAPI distributed endpoints with dependency override."""
    db1, db2, db3 = site_databases

    from app.core.database import get_site1_db, get_site2_db, get_site3_db

    async def override_db1():
        yield db1

    async def override_db2():
        yield db2

    async def override_db3():
        yield db3

    from app.core.deps import require_admin, require_healthcare_user
    from app.db.site1_models import User
    dummy_admin = User(id=1, username="test_admin", role="admin", is_active=True)

    app.dependency_overrides[get_site1_db] = override_db1
    app.dependency_overrides[get_site2_db] = override_db2
    app.dependency_overrides[get_site3_db] = override_db3
    app.dependency_overrides[require_admin] = lambda: dummy_admin
    app.dependency_overrides[require_healthcare_user] = lambda: dummy_admin

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            # 1. 2PC Create via API
            create_payload = {
                "encounter_id": 150001,
                "patient_nbr": 95001,
                "race": "Caucasian",
                "gender": "Female",
                "age": "[60-70)",
                "admission_type_id": 1,
                "time_in_hospital": 3,
                "diag_1": "250.01",
                "number_diagnoses": 1,
                "readmitted": "<30",
            }
            res_create = await client.post("/api/distributed/transaction/create", json=create_payload)
            assert res_create.status_code == 200
            assert res_create.json()["success"] is True

            # 2. Get Unified Encounter via API
            res_get = await client.get("/api/distributed/encounter/150001")
            assert res_get.status_code == 200
            data = res_get.json()
            assert data["encounter_id"] == 150001
            assert data["patient"]["patient_nbr"] == 95001

            # 3. Simulated failure via API
            fail_payload = {
                "encounter_id": 150002,
                "patient_nbr": 95002,
                "simulate_failure_at_site": "site2",
            }
            res_fail = await client.post("/api/distributed/transaction/create", json=fail_payload)
            assert res_fail.status_code == 400
            err = res_fail.json()["detail"]
            assert err["status"] == "ROLLED_BACK"

            # 4. Consistency Record Counts via API
            res_counts = await client.get("/api/distributed/consistency/record-counts")
            assert res_counts.status_code == 200
            assert "encounter_totals" in res_counts.json()

            # 5. Query Logs via API
            res_logs = await client.get("/api/distributed/logs")
            assert res_logs.status_code == 200
            assert len(res_logs.json()) > 0

            # 6. Metrics via API
            res_metrics = await client.get("/api/distributed/metrics")
            assert res_metrics.status_code == 200
            assert res_metrics.json()["total_queries"] > 0
    finally:
        app.dependency_overrides.clear()
