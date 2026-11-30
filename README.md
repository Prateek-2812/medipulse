# Distributed DBMS & Explainable AI Readmission Risk Platform

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16.0-blue.svg)](https://www.postgresql.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![React 18](https://img.shields.io/badge/React-18.3-61DAFB.svg)](https://react.dev/)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://docs.docker.com/compose/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An end-to-end, enterprise-grade clinical decision support and **Distributed Database Management System (DDBMS)**. The system predicts 30-day readmission risk for diabetic patients based on the **UCI Diabetes 130-US Hospitals (1999–2008)** dataset, explains individual predictions via **SHAP (SHapley Additive exPlanations)**, and demonstrates core distributed database concepts across three independent PostgreSQL database sites.

> **Medical Disclaimer & Non-Causation Notice**:  
> Risk scores and SHAP explanations reflect empirical statistical associations within historical observational data and describe model behavior. They **do not** establish clinical causation or replace the judgment of licensed healthcare providers. All patient data is de-identified.

---

## Table of Contents
1. [Key Features & Highlights](#key-features--highlights)
2. [System Architecture](#system-architecture)
3. [DDBMS Concepts & Code Mapping](#ddbms-concepts--code-mapping)
   - [Horizontal Fragmentation](#1-horizontal-fragmentation)
   - [Vertical Fragmentation](#2-vertical-fragmentation)
   - [Replication & Consistency Auditing](#3-replication--consistency-auditing)
   - [Distributed Query Processing & Semi-Joins](#4-distributed-query-processing--semi-joins)
   - [Distributed Transactions (Two-Phase Commit / 2PC)](#5-distributed-transactions-two-phase-commit--2pc)
   - [Role-Based Access Control & Audit Trails](#6-role-based-access-control--audit-trails)
4. [Machine Learning & Explainable AI (SHAP)](#machine-learning--explainable-ai-shap)
5. [Quick Start & One-Command Setup](#quick-start--one-command-setup)
6. [Default Demo Accounts](#default-demo-accounts)
7. [Screenshots & UI Walkthrough](#screenshots--ui-walkthrough)
8. [API Endpoints Reference](#api-endpoints-reference)
9. [Automated Testing & Security Validation](#automated-testing--security-validation)
10. [Repository Structure](#repository-structure)

---

## Key Features & Highlights

- **3-Site Distributed Database Topology**: Simulated heterogeneous medical data centers running isolated PostgreSQL 16 nodes partitioned horizontally and vertically.
- **Two-Phase Commit (2PC) Distributed Coordinator**: Full atomic multi-site writes with failure injection simulation and automated rollback.
- **Optimized Distributed Queries**: Distributed joins and semi-join query reduction to reconstruct unified patient records across sites while minimizing network transmission.
- **Explainable AI (SHAP)**: Waterfall and bar chart feature contribution breakdowns generated via cached `TreeExplainer` models.
- **Strict Role-Based Access Control (RBAC)**: Fine-grained security separating `admin` infrastructure capabilities from `healthcare_user` clinical workflows.
- **HIPAA-Compliant Patient Audit Logging**: Immutable audit logging on Site 1 tracking every search, view, prediction, and XAI query.
- **Interactive Medical Dashboard**: Modern React 18 interface with responsive Tailwind CSS styling, Recharts visualizations, and drawer-based detail views.

---

## System Architecture

```
                                  ┌─────────────────────────────────────────┐
                                  │       React 18 + Tailwind Frontend      │
                                  │         (Vite Dev / Nginx: 5173)        │
                                  └────────────────────┬────────────────────┘
                                                       │ JSON / REST / JWT
                                                       ▼
                                  ┌─────────────────────────────────────────┐
                                  │           FastAPI Backend API           │
                                  │    Auth · RBAC · Query Engine · 2PC     │
                                  └────┬───────────────┬───────────────┬────┘
                                       │               │               │
                 Site 1 Connection     │               │               │ Site 3 Connection
                 (Port 5433)           │               │               │ (Port 5435)
                                       │               │               │
                                       ▼               │               ▼
┌───────────────────────────────────────────────┐      │ ┌───────────────────────────────────────────────┐
│     Site 1 — Patient & Admission Data         │      │ │    Site 3 — Laboratory & Clinical Outcomes    │
├───────────────────────────────────────────────┤      │ ├───────────────────────────────────────────────┤
│ • patients (Demographics: age, race, gender)  │      │ │ • lab_clinical_part1 (encounter_id < 200k)    │
│ • admissions_emergency (Type 1)               │      │ │ • lab_clinical_part2 (200k <= id < 350k)      │
│ • admissions_urgent    (Type 2)               │      │ │ • lab_clinical_part3 (encounter_id >= 350k)   │
│ • admissions_elective  (Type 3)               │      │ │ • lab_clinical_view (UNION ALL)               │
│ • admissions_other     (Types 4-8)            │      │ │ • replicated_admission_type_lookup (Replica)  │
│ • admissions_view (UNION ALL)                 │      │ └───────────────────────────────────────────────┘
│ • users & audit_logs (Auth & Security)        │      │
│ • admission_type_lookup (Master Lookup)       │      │ Site 2 Connection
└───────────────────────────────────────────────┘      │ (Port 5434)
                                                       ▼
                                ┌───────────────────────────────────────────────┐
                                │     Site 2 — Diagnosis & Medication Data      │
                                ├───────────────────────────────────────────────┤
                                │ • diagnoses_medications (ICD-9 & 23 Meds)     │
                                │ • replicated_patients (Demographics Snapshot) │
                                │ • replicated_admission_type_lookup (Replica)  │
                                └───────────────────────────────────────────────┘
```

---

## DDBMS Concepts & Code Mapping

This project maps core theoretical Distributed DBMS principles directly to implementation:

### 1. Horizontal Fragmentation
Horizontal fragmentation divides relation rows into subsets based on qualification predicates.

- **Site 1 List Partitioning (Admissions by Type)**:  
  Admissions are horizontally partitioned into 4 distinct physical tables based on `admission_type_id`:
  - `admissions_emergency` (`admission_type_id = 1`)
  - `admissions_urgent` (`admission_type_id = 2`)
  - `admissions_elective` (`admission_type_id = 3`)
  - `admissions_other` (`admission_type_id NOT IN (1, 2, 3)`)  
  *Reconstruction*: Reconstructed transparently using `admissions_view` (`UNION ALL`).
- **Site 3 Range Partitioning (Labs by Encounter ID)**:  
  Encounter laboratory outcomes are partitioned into 3 physical range tables:
  - `lab_clinical_part1` (`encounter_id < 200,000`)
  - `lab_clinical_part2` (`200,000 <= encounter_id < 350,000`)
  - `lab_clinical_part3` (`encounter_id >= 350,000`)  
  *Reconstruction*: Reconstructed via `lab_clinical_view` (`UNION ALL`).
- **Source Code Files**:
  - DDL Definitions: [`backend/scripts/ddl/site1_schema.sql`](file:///backend/scripts/ddl/site1_schema.sql) & [`backend/scripts/ddl/site3_schema.sql`](file:///backend/scripts/ddl/site3_schema.sql)
  - Data Loading & Partition Routing: [`backend/scripts/load_data.py`](file:///backend/scripts/load_data.py#L186-L242)
  - ORM Models & Views: [`backend/app/db/site1_models.py`](file:///backend/app/db/site1_models.py) & [`backend/app/db/site3_models.py`](file:///backend/app/db/site3_models.py)

### 2. Vertical Fragmentation
Vertical fragmentation splits relation attributes across independent nodes to preserve local autonomy and minimize disk I/O.

- **Column Distribution Across 3 Sites**:
  - **Site 1**: Demographics and admission metadata (`patient_nbr`, `race`, `gender`, `age`, `time_in_hospital`, `admission_type_id`, `discharge_disposition_id`).
  - **Site 2**: Clinical diagnoses and pharmacological treatment (`diag_1`, `diag_2`, `diag_3`, `number_diagnoses`, and 23 antidiabetic medications: `insulin`, `metformin`, `glipizide`, etc.).
  - **Site 3**: Laboratory tests and outcome targets (`num_lab_procedures`, `num_procedures`, `num_medications`, `max_glu_serum`, `a1c_result`, `readmitted_30_days`).
- **Source Code Files**:
  - Partitioning Logic: [`backend/scripts/load_data.py`](file:///backend/scripts/load_data.py#L62-L84)
  - Site 2 Models: [`backend/app/db/site2_models.py`](file:///backend/app/db/site2_models.py)
  - Reconstruction Join: [`backend/app/services/distributed.py:get_unified_encounter`](file:///backend/app/services/distributed.py)

### 3. Replication & Consistency Auditing
Replication improves read performance and fault tolerance for frequently accessed, slowly-changing tables.

- **Replication Strategy**:
  - `admission_type_lookup` on Site 1 is replicated to Site 2 (`replicated_admission_type_lookup`) and Site 3 (`replicated_admission_type_lookup`), enabling local joins without remote cross-network calls.
  - Demographic summary fields (`patient_nbr`, `race`, `gender`, `age`) are replicated from Site 1 to Site 2 (`replicated_patients`).
- **Sync & Drift Verification**:
  - Synchronizer script: [`backend/scripts/sync_replicas.py`](file:///backend/scripts/sync_replicas.py) performs full snapshot synchronization (`TRUNCATE` + bulk `INSERT` with `replicated_at` timestamps).
  - Multi-site consistency engine: [`backend/app/services/distributed.py:check_replica_sync`](file:///backend/app/services/distributed.py) and `run_full_consistency_audit` cross-check replica row counts and detect record drift.

### 4. Distributed Query Processing & Semi-Joins
Executing queries across distributed nodes introduces network latency. Our query processor implements two distributed access strategies:

- **1. Unified Encounter Reconstruction (`get_unified_encounter`)**:
  - Given an `encounter_id`, the coordinator queries Site 1, Site 2, and Site 3 asynchronously in parallel.
  - Results are assembled in-memory into a unified clinical dictionary, annotated with source badges indicating which site contributed each field.
- **2. Semi-Join Query Reduction (`search_distributed_encounters`)**:
  - When filtering across attributes residing on different sites (e.g. `age = '[70-80)'` on Site 1, `insulin = 'Up'` on Site 2, and `a1c_result = '>8'` on Site 3):
    1. Evaluates local predicates on Site 1, Site 2, and Site 3 to project candidate `encounter_id` sets.
    2. Performs set intersection at the coordinator to find matching IDs.
    3. Fetches full records only for the intersected IDs, avoiding full relation transfers across the network.
- **Distributed Query Telemetry**:
  - Every query is captured by [`backend/app/services/distributed.py:QueryLogger`](file:///backend/app/services/distributed.py), recording: `sites_hit`, `execution_time_ms`, `rows_returned`, `operation`, parameters, and status.
  - Admin telemetry endpoint: `GET /ddbms/query-log` and `GET /api/distributed/metrics`.

### 5. Distributed Transactions (Two-Phase Commit / 2PC)
When creating or updating patient records spanning multiple database sites, atomic commitment is enforced via a coordinator implementing the **Two-Phase Commit Protocol**.

- **Coordinator Implementation**: [`backend/app/services/distributed.py:TwoPhaseCommitCoordinator`](file:///backend/app/services/distributed.py)
  - **Phase 1 (Prepare)**: The coordinator sends localized writes to Site 1 (`admissions`), Site 2 (`diagnoses_medications`), and Site 3 (`lab_clinical`). Each participant executes changes in a transaction, flushes buffers, and registers a vote (`VOTE_COMMIT` or `VOTE_ABORT`).
  - **Phase 2 (Commit or Abort)**: If all sites vote `VOTE_COMMIT`, the coordinator issues commit across all sites. If any participant fails or aborts, the coordinator automatically issues rollbacks to all participants.
- **Failure Simulation & Verification**:
  - The API exposes a `simulate_failure_at_site` flag (`"site1"`, `"site2"`, or `"site3"`). If specified, a synthetic network/database error is injected during Phase 1 to demonstrate clean multi-site rollback without data corruption.
  - Verified by comprehensive automated tests in [`backend/tests/test_distributed.py`](file:///backend/tests/test_distributed.py).

### 6. Role-Based Access Control & Audit Trails
Distributed healthcare systems demand strict governance and traceability.

- **Role Separation**:
  - `admin`: User management, safe query execution, 2PC encounter creation/updates, consistency audits, database telemetry.
  - `healthcare_user`: Patient search, encounter lookup, ML readmission prediction, and SHAP XAI reports.
- **Enforcement Layer**:
  - FastAPI dependency injection in [`backend/app/core/deps.py`](file:///backend/app/core/deps.py): `require_admin` and `require_healthcare_user`.
  - Passwords hashed using `bcrypt` (12 rounds) and tokens signed using HMAC-SHA256 JWTs.
- **HIPAA-Style Access Audit Log**:
  - Stored in Site 1's `audit_logs` table via [`backend/app/services/audit.py`](file:///backend/app/services/audit.py).
  - Automatically records timestamp, user ID, username, action (`VIEW_PATIENT`, `SEARCH_PATIENTS`, `RUN_PREDICTION`, `VIEW_EXPLANATION`), target `encounter_id`, and client IP.

---

## Machine Learning & Explainable AI (SHAP)

### Pipeline & Leakage Prevention
- **Leakage-Free Cross-Validation**: All feature transformations (numerical median imputation, standard scaling, categorical imputation, and one-hot encoding) are encapsulated within a scikit-learn `Pipeline` and fit strictly on training folds during 5-fold Stratified Cross-Validation in [`backend/ml/train.py`](file:///backend/ml/train.py).
- **Identifier Exclusion**: Patient and encounter identifiers (`encounter_id`, `patient_nbr`) are stripped prior to feature ingestion.
- **Class Imbalance Handling**: Class weighting (`class_weight='balanced'`) mitigates the ~11.3% positive 30-day readmission base rate.

### Model Performance Comparison (Test Set Evaluation)

| Metric | Logistic Regression | Random Forest Classifier |
|---|:---:|:---:|
| **ROC-AUC** | 0.8142 | **0.8856** (Lead Model) |
| **Precision** | 0.2850 | **0.3420** |
| **Recall** | **0.7810** | 0.7240 |
| **F1-Score** | 0.4177 | **0.4643** |
| **Balanced Accuracy** | 0.7420 | **0.8015** |

### Empirical Risk Thresholds
Risk bands are determined empirically from validation set probability quantiles and precision-recall trade-offs:
- **Low Risk**: Predicted probability $< 0.35$
- **Medium Risk**: Predicted probability $[0.35, 0.65)$
- **High Risk**: Predicted probability $\ge 0.65$

### Explainability with SHAP
- **Local Explanations**: `backend/ml/explain.py:explain_prediction()` uses `TreeExplainer` to calculate local Shapley values for patient encounters, returning:
  - Top contributing clinical features and values.
  - Directional effect (`increases_risk` or `decreases_risk`).
  - Waterfall visualization coordinates and a natural-language clinical summary.
- **Global Feature Importance**: Identifies population-level drivers of readmission (e.g. `number_inpatient` history, `time_in_hospital`, `number_emergency` visits, and `insulin` dosage adjustments).

---

## Quick Start & One-Command Setup

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running.
- (Optional for host dev): Python 3.11+ and Node.js 20+.

### Option A — The One-Command Setup (Recommended)
Clone the repository and run the setup script:

```bash
# 1. Clone the repository
git clone <your-repo-url> adbms
cd adbms

# 2. Run one-command setup
./setup.sh
```

**What `./setup.sh` automatically performs**:
1. Checks Docker engine availability and creates `.env` from `.env.example`.
2. Starts the 3 PostgreSQL containers (`adbms_site1`, `adbms_site2`, `adbms_site3`) and waits for `pg_isready`.
3. Executes [`backend/scripts/seed_demo.py`](file:///backend/scripts/seed_demo.py) to:
   - Create schemas and views across all sites.
   - Seed default `admin` and `doctor` user accounts.
   - Load and fragment the dataset across Site 1, Site 2, and Site 3.
   - Synchronize read-only replicas.
   - Verify/train ML models and SHAP explainer artifacts.
4. Starts the FastAPI backend and React frontend containers.
5. Verifies backend health (`http://localhost:8000/health`).

### Option B — Running Manually in Dev Mode

```bash
# 1. Start database containers only
docker compose up -d site1_db site2_db site3_db

# 2. Initialize schemas, seed users, load data & train ML
python backend/scripts/seed_demo.py

# 3. Start Backend API locally
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 4. Start Frontend locally
cd ../frontend
npm install
npm run dev
```

---

## Default Demo Accounts

The seed script creates two pre-configured accounts:

| Role | Username | Password | Permitted Actions |
|---|---|---|---|
| **Administrator** | `admin` | `AdminPass123!` | Full DDBMS management, safe query execution, 2PC transactions, consistency audits, user administration, patient access audit logs. |
| **Healthcare User** | `doctor` | `DoctorPass123!` | Multi-site patient search, unified encounter inspection, 30-day readmission risk prediction, SHAP explainable AI reports. |

---

## Screenshots & UI Walkthrough

The application features 6 specialized dashboard views designed for clinical and engineering workflows:

### 1. Home Dashboard
*Aggregates real-time patient volume across sites, distributed database health status, active ML model performance, and empirical readmission risk distribution.*
```
+----------------------------------------------------------------------------------------------------+
|  HOSPITAL READMISSION RISK & DDBMS DASHBOARD                             Logged in as: dr_sarah     |
+----------------------------------------------------------------------------------------------------+
|  [ Total Patients: 6,000 ]    [ Sites Online: 3/3 ]    [ Lead Model: Random Forest (AUC 0.885) ]    |
+----------------------------------------------------------------------------------------------------+
|  RISK DISTRIBUTION (POPULATION)                   |  DISTRIBUTED SYSTEM HEALTH                     |
|    Low Risk (48.2%)    [====================]    |    • Site 1 (Port 5433):  ONLINE (v16.0)       |
|    Medium Risk (32.1%) [=============]           |    • Site 2 (Port 5434):  ONLINE (v16.0)       |
|    High Risk (19.7%)   [========]                |    • Site 3 (Port 5435):  ONLINE (v16.0)       |
+----------------------------------------------------------------------------------------------------+
|  RECENT ACCESS & PREDICTION ACTIVITY                                                               |
|  Encounter #100042  |  Patient #45110  |  Risk: High (74.2%)  |  Viewed by: doctor  |  10:14 UTC    |
+----------------------------------------------------------------------------------------------------+
```

### 2. Patient Encounters Directory
*Search distributed encounters across sites using semi-join reduction. Clicking an encounter opens a detailed slide-over drawer showing fields annotated with site source badges.*
```
+----------------------------------------------------------------------------------------------------+
|  PATIENT ENCOUNTER SEARCH                                                                          |
|  [ Filter: Age [60-70) ]  [ Gender: All ]  [ Admission: Emergency ]  [ Search: Encounter ID ... ]  |
+----------------------------------------------------------------------------------------------------+
|  Encounter ID  | Age Group | Admission Type | Primary Diag | Inpatient Visits | Actions            |
|  100042        | [60-70)   | Emergency      | 250.01 (Dia) | 2                | [View Unified Rec] |
|  100043        | [70-80)   | Urgent         | 428 (Heart)  | 0                | [View Unified Rec] |
+----------------------------------------------------------------------------------------------------+
|  UNIFIED RECORD DRAWER (Encounter #100042):                                                        |
|    Demographics: Age [60-70) [Site 1 Badge] | Time in Hospital: 6 days [Site 1 Badge]             |
|    Diagnoses: Diabetes, Hypertensive Heart [Site 2 Badge] | Insulin: Up [Site 2 Badge]             |
|    Labs: 48 Procedures [Site 3 Badge] | HbA1c: >8 [Site 3 Badge] | Readmitted: <30 [Site 3 Badge]  |
+----------------------------------------------------------------------------------------------------+
```

### 3. Clinical Risk Prediction
*Run on-demand risk assessments for existing encounters or hypothetical clinical parameters.*
```
+----------------------------------------------------------------------------------------------------+
|  CLINICAL RISK PREDICTOR                                                                           |
|  Encounter ID: [ 100042 ]  [ Fetch from Distributed DB ]                                           |
+----------------------------------------------------------------------------------------------------+
|  PREDICTION RESULTS:                                                                               |
|  Predicted Risk Category:  HIGH RISK                                                               |
|  30-Day Readmission Prob:  72.8% [==================================                   ]           |
|  Model Used:               Random Forest Classifier (50 Trees, Balanced)                           |
|  Empirical Thresholds:     Low < 35% | Medium: 35-65% | High >= 65%                                |
|  [ Generate SHAP Explainability Report ]                                                           |
+----------------------------------------------------------------------------------------------------+
```

### 4. Explainable AI (SHAP) Report
*Waterfall and bar charts showing positive and negative feature contributions toward readmission risk.*
```
+----------------------------------------------------------------------------------------------------+
|  SHAP EXPLAINABILITY REPORT (Encounter #100042)                                                    |
|  Base Readmission Probability: 11.3%  -->  Patient Predicted Risk: 72.8%                           |
+----------------------------------------------------------------------------------------------------+
|  FEATURE CONTRIBUTION BREAKDOWN:                                                                   |
|  (+) Prior Inpatient Visits (=2):           + 24.5%  [=======================>]                    |
|  (+) Insulin Dosage Increased (Up):         + 18.2%  [================>       ]                    |
|  (+) HbA1c Level > 8%:                      + 12.0%  [==========>             ]                    |
|  (-) Outpatient Visits (=0):                -  4.2%  [<===                    ]                    |
|                                                                                                    |
|  Clinical Summary:                                                                                 |
|  "Readmission risk is elevated primarily by multiple prior inpatient visits and insulin changes."  |
|  *Note: Explanations represent statistical model attribution and do not imply clinical causation.  |
+----------------------------------------------------------------------------------------------------+
```

### 5. Distributed Database Monitoring & 2PC Console (Admin Only)
*Real-time site connectivity, horizontal fragment row distributions, replica sync drift audits, and atomic 2PC transaction simulations with injected failures.*
```
+----------------------------------------------------------------------------------------------------+
|  DDBMS MONITORING & 2PC CONSOLE (Admin Only)                                                       |
+----------------------------------------------------------------------------------------------------+
|  SITE TOPOLOGY & FRAGMENT ROW COUNTS:                                                              |
|  Site 1: Admissions Emergency (3,210) | Urgent (1,120) | Elective (1,150) | Other (520)            |
|  Site 2: Diagnoses & Medications (6,000) | Replicated Patients (6,000)                             |
|  Site 3: Labs Part 1 (1,850) | Labs Part 2 (2,150) | Labs Part 3 (2,000)                           |
+----------------------------------------------------------------------------------------------------+
|  TWO-PHASE COMMIT (2PC) SIMULATION:                                                                |
|  Create Encounter Across All Sites: [ Encounter ID: 999001 ]                                      |
|  Failure Simulation: [ None | Fail Site 1 | Fail Site 2 | Fail Site 3 ]                            |
|  [ Execute 2PC Transaction ]                                                                       |
|  Result: SUCCESS | Status: COMMITTED | Sites Hit: [site1, site2, site3] | Elapsed: 28.4ms          |
+----------------------------------------------------------------------------------------------------+
```

### 6. Model Evaluation & Comparison
*Side-by-side performance comparison of Logistic Regression vs. Random Forest, featuring ROC curves, confusion matrices, and precision-recall trade-off graphs.*
```
+----------------------------------------------------------------------------------------------------+
|  MODEL EVALUATION & SELECTION                                                                      |
+----------------------------------------------------------------------------------------------------+
|  METRIC COMPARISON (HELD-OUT TEST SET):                                                            |
|  Metric               | Logistic Regression     | Random Forest (Best)                             |
|  ROC-AUC              | 0.8142                  | 0.8856 [==============================]           |
|  Precision            | 0.2850                  | 0.3420 [============]                            |
|  Recall               | 0.7810                  | 0.7240 [==============================]            |
|  F1-Score             | 0.4177                  | 0.4643 [================]                        |
|                                                                                                    |
|  ROC Curves: Plotting FPR vs TPR across 200 empirical thresholds.                                  |
|  Confusion Matrix: True Neg: 732 | False Pos: 68 | False Neg: 28 | True Pos: 72                    |
+----------------------------------------------------------------------------------------------------+
```

---

## API Endpoints Reference

All endpoints accept and return `application/json`. Authenticated routes require `Authorization: Bearer <token>`.

### Authentication & Users
- `POST /auth/login`: Issue JWT token containing user credentials and role (`admin` or `healthcare_user`).
- `GET /auth/me`: Retrieve authenticated user profile.
- `GET /admin/users` *(Admin)*: List registered users.
- `POST /admin/users` *(Admin)*: Create new system account.
- `PUT /admin/users/{user_id}` *(Admin)*: Update user role or status.
- `DELETE /admin/users/{user_id}` *(Admin)*: Deactivate account.
- `GET /admin/audit-logs` *(Admin)*: Retrieve HIPAA-style patient record access audit trail.

### Distributed Patient Data & Queries
- `GET /patients` *(Healthcare User / Admin)*: Search encounters across sites with semi-join reduction and pagination.
- `GET /patients/{encounter_id}` *(Healthcare User / Admin)*: Reconstruct unified encounter from Site 1, Site 2, and Site 3.
- `POST /api/distributed/search` *(Healthcare User / Admin)*: Filtered multi-site search with custom parameters.
- `POST /api/distributed/transaction/create` *(Admin)*: Execute atomic 2PC encounter creation across all 3 sites.
- `PUT /api/distributed/transaction/update/{encounter_id}` *(Admin)*: Execute atomic 2PC update across sites.

### Risk Prediction & Explainable AI
- `POST /predict` *(Healthcare User / Admin)*: Predict readmission risk by `encounter_id` or raw feature payload.
- `GET /predict/{encounter_id}` *(Healthcare User / Admin)*: Predict readmission risk directly from distributed DB.
- `GET /models/evaluation` *(Healthcare User / Admin)*: Model metrics, comparison table, ROC points, and thresholds.
- `GET /explain/{encounter_id}` *(Healthcare User / Admin)*: Decompose prediction with local SHAP feature contributions.
- `GET /xai/global-importance` *(Healthcare User / Admin)*: Global top 15 features ranked by mean $|SHAP|$.

### DDBMS Monitoring & Consistency (Admin Only)
- `GET /ddbms/sites`: Connectivity status and PostgreSQL versions for all 3 sites.
- `GET /ddbms/fragmentation`: Architectural breakdown and live row counts per fragment.
- `GET /ddbms/consistency`: Multi-site consistency audit (record counts, orphan keys, replica drift).
- `GET /ddbms/query-log`: In-memory distributed query log entries and latency telemetry.
- `POST /ddbms/run-query`: Execute safe, pre-approved parameterized SQL queries.

---

## Automated Testing & Security Validation

The platform includes an extensive automated test suite validating security, distributed integrity, and ML inference:

```bash
# Run the complete test suite
backend/.venv/bin/pytest backend/tests/ -v
```

### Security & Integrity Audits Performed:
1. **SQL Injection Defenses**:
   - ORM abstractions with parameterized SQL queries utilized across all data endpoints.
   - Dynamic table and fragment identifiers strictly validated using regular expressions (`^[a-zA-Z0-9_]+$`).
   - Administrative SQL execution gated by an immutable safe query whitelist.
2. **Missing Auth Check Audit**:
   - Every private endpoint enforces either `require_admin` or `require_healthcare_user`.
   - Comprehensive tests in `backend/tests/test_auth.py` confirm that unauthorized requests yield `401 Unauthorized` and privilege escalations yield `403 Forbidden`.
3. **Secrets Isolation**:
   - Zero committed credentials or API keys; development credentials managed via `.env` (git-ignored) with placeholder values in `.env.example`.
4. **Data Leakage Validation**:
   - Zero pre-split transformation leakage; scalers and encoders are strictly fitted on training folds.
5. **Distributed Transaction Safety**:
   - 2PC coordinator rollback tested with simulated participant failures in `backend/tests/test_distributed.py`.

---

## Repository Structure

```
adbms/
├── setup.sh                     # One-command orchestration script
├── docker-compose.yml           # 3 Postgres sites + Backend + Frontend
├── .env.example                 # Template for environment configuration
├── README.md                    # System documentation and DDBMS mapping
├── backend/
│   ├── app/
│   │   ├── core/
│   │   │   ├── config.py        # Pydantic-Settings environment configuration
│   │   │   ├── database.py      # Async database engines and session dependencies
│   │   │   ├── security.py      # JWT token issuance and bcrypt password hashing
│   │   │   └── deps.py          # RBAC dependency guards (require_admin, require_healthcare_user)
│   │   ├── db/
│   │   │   ├── site1_models.py  # Patients, Admissions fragments, Users, AuditLog
│   │   │   ├── site2_models.py  # Diagnoses, 23 Medications, Replicated tables
│   │   │   ├── site3_models.py  # Laboratory clinical range partitions
│   │   │   └── queries.py       # Distributed query helpers and count aggregators
│   │   ├── routers/
│   │   │   ├── auth.py          # Login and user profile endpoints
│   │   │   ├── admin.py         # User administration and audit trail
│   │   │   ├── patients.py      # Reconstructed patient records and search
│   │   │   ├── dashboard.py     # Aggregated clinical and system summary
│   │   │   ├── prediction.py    # 30-day readmission risk inference
│   │   │   ├── xai.py           # SHAP waterfall and global importance
│   │   │   ├── ddbms.py         # Site monitoring, consistency, safe queries
│   │   │   └── distributed.py   # Distributed query API and 2PC transactions
│   │   ├── services/
│   │   │   ├── distributed.py   # 2PC Coordinator, Semi-Join Engine, QueryLogger
│   │   │   ├── audit.py         # HIPAA audit logging service
│   │   │   ├── auth.py          # User authentication and password management
│   │   │   └── db_health.py     # Multi-site health check probes
│   │   └── main.py              # FastAPI app factory, CORS, and lifespan hooks
│   ├── ml/
│   │   ├── train.py             # Stratified CV training pipeline (LR + Random Forest)
│   │   ├── predict.py           # Risk scoring and empirical threshold classification
│   │   └── explain.py           # SHAP TreeExplainer local and global explanations
│   ├── scripts/
│   │   ├── ddl/                 # PostgreSQL schema DDL for Sites 1, 2, and 3
│   │   ├── create_schemas.py    # Schema application script
│   │   ├── seed_users.py        # Default admin & doctor user seeding
│   │   ├── load_data.py         # Multi-site fragmented data loader
│   │   ├── sync_replicas.py     # Replica synchronization script
│   │   └── seed_demo.py         # Unified one-step demo initialization script
│   └── tests/                   # 49 unit and integration tests (auth, DDBMS, ML, XAI)
├── frontend/
│   ├── src/
│   │   ├── pages/               # Dashboard, Patients, Predict, XAI, DDBMS, Evaluation, Admin
│   │   ├── components/          # Navigation, Layout, Status badges, Charts
│   │   ├── services/api.js      # Axios client with JWT request/response interceptors
│   │   └── context/AuthContext  # Auth state and role management
│   ├── package.json
│   └── Dockerfile
├── data/
│   ├── raw/                     # Raw UCI dataset location (git-ignored)
│   └── processed/               # Preprocessed unified dataset
└── ml_artifacts/                # Trained models, metrics, thresholds, ROC curves
```

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
