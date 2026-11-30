# Distributed Database Fragmentation Strategy

**Project:** Diabetes Patient Readmission Risk Prediction  
**Dataset:** UCI Diabetes 130-US Hospitals (101,766 encounters)

---

## 1. Overview

The UCI dataset is partitioned across three simulated PostgreSQL sites to
demonstrate **distributed DBMS** concepts.  Each site represents a distinct
hospital department with its own area of responsibility.  The two main
fragmentation techniques applied are **vertical fragmentation** (splitting
columns) and **horizontal fragmentation** (splitting rows).

```
┌──────────────────────────────────────────────────────────────────┐
│                      Full Logical Table                          │
│           (encounter_id as the distributed join key)             │
└─────────────┬─────────────────────────┬────────────────┬────────┘
              │                         │                │
       ┌──────▼──────┐          ┌───────▼──────┐  ┌─────▼──────┐
       │   SITE 1    │          │   SITE 2     │  │  SITE 3    │
       │  Port 5433  │          │  Port 5434   │  │  Port 5435 │
       └─────────────┘          └──────────────┘  └────────────┘
```

---

## 2. Vertical Fragmentation

Vertical fragmentation divides the columns of the logical patient-encounter
record into three disjoint subsets, each stored at a different site.  Every
fragment shares the `encounter_id` primary key so that a complete record can
be reconstructed by joining the three sites on that key.

### Column-to-Site Mapping

| Column Group | Site | Table |
|---|---|---|
| `patient_nbr`, `race`, `gender`, `age` | 1 | `patients` |
| `encounter_id`, `admission_type_id`, `discharge_disposition_id`, `admission_source_id`, `time_in_hospital`, `number_outpatient`, `number_emergency`, `number_inpatient` | 1 | `admissions_*` |
| `diag_1`, `diag_2`, `diag_3`, `number_diagnoses`, 23 medication columns, `change`, `diabetes_med` | 2 | `diagnoses_medications` |
| `num_lab_procedures`, `num_procedures`, `num_medications`, `max_glu_serum`, `a1c_result`, `readmitted`, `readmitted_30_days` | 3 | `lab_clinical_part*` |

### Correctness Property

Vertical fragmentation is correct if:

1. **Completeness** — every attribute of the original relation appears in at
   least one fragment.  ✓ (every column is assigned to exactly one site)
2. **Reconstruction** — the original relation can be recovered by joining all
   fragments on the primary key (`encounter_id`).  ✓
3. **Disjointness** — no non-key attribute appears in more than one fragment
   (the primary key `encounter_id` is the only shared column).  ✓

---

## 3. Horizontal Fragmentation

### 3.1 Site 1 — Admissions (by `admission_type_id`)

The `admissions` relation is split into four mutually exclusive subsets based
on how the patient was admitted.  This is a **primary horizontal fragment**
defined by a simple predicate on a categorical attribute.

| Fragment Table | Predicate | Typical Size |
|---|---|---|
| `admissions_emergency` | `admission_type_id = 1` | ~54 k rows |
| `admissions_urgent`    | `admission_type_id = 2` | ~17 k rows |
| `admissions_elective`  | `admission_type_id = 3` | ~16 k rows |
| `admissions_other`     | `admission_type_id NOT IN (1,2,3) OR NULL` | ~15 k rows |

**Rationale:** Admission type is a natural operational boundary in a hospital.
Emergency departments typically have much higher readmission rates.
Separating these rows enables efficient queries that target only emergency
admissions (the dominant group) without scanning the other fragments.

**Reconstruction view:**
```sql
CREATE VIEW admissions_view AS
    SELECT *, 'emergency' AS fragment FROM admissions_emergency
    UNION ALL SELECT *, 'urgent'    AS fragment FROM admissions_urgent
    UNION ALL SELECT *, 'elective'  AS fragment FROM admissions_elective
    UNION ALL SELECT *, 'other'     AS fragment FROM admissions_other;
```

### 3.2 Site 3 — Lab & Clinical Data (by `encounter_id` range)

The `lab_clinical` relation is split into three equal-width range partitions
on `encounter_id`.  This is an **equal-width range horizontal fragment**.

| Fragment Table | Range Predicate | Approx. Rows |
|---|---|---|
| `lab_clinical_part1` | `encounter_id < 200 000` | ~33 k |
| `lab_clinical_part2` | `200 000 ≤ encounter_id < 350 000` | ~34 k |
| `lab_clinical_part3` | `encounter_id ≥ 350 000` | ~34 k |

> The UCI dataset encounter IDs span approximately 12 522 – 443 879.
> The fixed boundaries 200 000 / 350 000 were chosen to produce roughly
> equal-sized partitions.  Exact counts vary with the dataset version.

**Rationale:** Range partitioning on the surrogate key distributes lab
data evenly across storage nodes.  In a real system, the application layer
(or a distributed query coordinator) can prune unnecessary partitions by
inspecting the encounter_id predicate before sending a query.

**Reconstruction view:**
```sql
CREATE VIEW lab_clinical_view AS
    SELECT *, 1 AS part FROM lab_clinical_part1
    UNION ALL SELECT *, 2 AS part FROM lab_clinical_part2
    UNION ALL SELECT *, 3 AS part FROM lab_clinical_part3;
```

### Correctness Properties of Horizontal Fragmentation

1. **Completeness** — every row in the original table satisfies the predicate
   of exactly one fragment.  ✓  (CHECK constraints enforce mutual exclusion)
2. **Reconstruction** — UNION ALL of all fragments equals the original
   relation.  ✓
3. **Disjointness** — the predicates are mutually exclusive (range boundaries
   are non-overlapping).  ✓

---

## 4. Replication

| Source Table | Source Site | Replica Table | Destination Site | Strategy |
|---|---|---|---|---|
| `admission_type_lookup` | Site 1 | `replicated_admission_type_lookup` | Site 2 | Full replace |
| `admission_type_lookup` | Site 1 | `replicated_admission_type_lookup` | Site 3 | Full replace |
| `patients`              | Site 1 | `replicated_patients`              | Site 2 | Full replace |

**Strategy:** Synchronous full-replace replication.  The `sync_replicas.py`
script issues a `TRUNCATE` followed by a bulk `INSERT` in a single transaction.

**Rationale:**
- `admission_type_lookup` is a tiny, static table (8 rows).  Replicating it
  to Sites 2 and 3 avoids a cross-site lookup on every query that needs to
  display the admission-type description.
- `replicated_patients` on Site 2 allows diagnosis/medication queries to
  filter or group by patient demographics (age, gender, race) without a
  round-trip to Site 1.

**Consistency note:** Full replace ensures the replicas are always consistent
with the source after a sync run.  In a production system this would be
replaced by logical replication (PostgreSQL logical replication slots or a
CDC tool) to keep replicas up-to-date in near real time.

---

## 5. Distributed Join Pattern

Because the sites are separate PostgreSQL instances, cross-site SQL JOINs are
not possible.  The application layer (FastAPI, `app/db/queries.py`) implements
a **distributed semi-join** pattern:

```
  App                  Site 1                  Site 2               Site 3
   │── SELECT adm ──▶  admissions_*             │                     │
   │◀─ admission row ──│                         │                     │
   │── SELECT dm ──────────────────────▶ diagnoses_medications         │
   │◀─ diagmed row ───────────────────────────── │                     │
   │── SELECT lab ────────────────────────────────────────▶ lab_clinical_part*
   │◀─ lab row ──────────────────────────────────────────────────────── │
   │── MERGE in Python ────────────────────────────────────────────── ─ │
```

The `get_full_encounter(encounter_id)` function in `queries.py` performs this
merge and returns a unified JSON document.

---

## 6. File Structure

```
backend/
├── app/db/
│   ├── base.py            # Per-site DeclarativeBase classes
│   ├── site1_models.py    # Patient, Admission*, AdmissionTypeLookup
│   ├── site2_models.py    # DiagnosisMedication, Replicated*
│   ├── site3_models.py    # LabClinical*, Replicated*
│   └── queries.py         # Distributed query helpers
└── scripts/
    ├── ddl/
    │   ├── site1_schema.sql   # Site 1 DDL (patients, admissions + fragments)
    │   ├── site2_schema.sql   # Site 2 DDL (diagnoses, medications, replicas)
    │   └── site3_schema.sql   # Site 3 DDL (lab_clinical + fragments, replica)
    ├── create_schemas.py      # Applies DDL to all 3 sites
    ├── load_data.py           # Reads CSV, fragments, and inserts into all sites
    └── sync_replicas.py       # Synchronises replicated tables
```
