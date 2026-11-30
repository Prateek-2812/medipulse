-- =============================================================================
-- SITE 1 — Patient & Admission Data
-- Vertical fragment:  demographics + encounter-level admission info
-- Horizontal fragment: admissions split by admission_type_id into 4 sub-tables
-- =============================================================================

-- ─── Lookup: Admission Type (source of truth — replicated to Sites 2 & 3) ────
CREATE TABLE IF NOT EXISTS admission_type_lookup (
    id          SMALLINT    PRIMARY KEY,
    description VARCHAR(60) NOT NULL
);

INSERT INTO admission_type_lookup (id, description) VALUES
    (1, 'Emergency'),
    (2, 'Urgent'),
    (3, 'Elective'),
    (4, 'Newborn'),
    (5, 'Not Available'),
    (6, 'NULL'),
    (7, 'Trauma Center'),
    (8, 'Not Mapped')
ON CONFLICT (id) DO NOTHING;

-- ─── Lookup: Discharge Disposition ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS discharge_disposition_lookup (
    id          SMALLINT    PRIMARY KEY,
    description VARCHAR(100) NOT NULL
);

-- ─── Lookup: Admission Source ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS admission_source_lookup (
    id          SMALLINT    PRIMARY KEY,
    description VARCHAR(100) NOT NULL
);

-- ─── Patient Demographics ─────────────────────────────────────────────────────
-- Grain: one row per unique patient_nbr
-- This table is the replication source for Site 2.
CREATE TABLE IF NOT EXISTS patients (
    patient_nbr BIGINT       PRIMARY KEY,
    race        VARCHAR(25),        -- 'Caucasian', 'African American', etc.
    gender      VARCHAR(10)  NOT NULL,
    age         VARCHAR(10)  NOT NULL  -- '[0-10)', '[10-20)', …, '[90-100)'
);

CREATE INDEX IF NOT EXISTS idx_patients_race   ON patients (race);
CREATE INDEX IF NOT EXISTS idx_patients_gender ON patients (gender);
CREATE INDEX IF NOT EXISTS idx_patients_age    ON patients (age);

-- ─── Admissions — LOGICAL table (schema reference, kept empty) ───────────────
-- In the physical distributed design, rows live only in the four
-- fragment tables below.  This table defines the canonical columns.
CREATE TABLE IF NOT EXISTS admissions (
    encounter_id              BIGINT   PRIMARY KEY,
    patient_nbr               BIGINT   NOT NULL REFERENCES patients (patient_nbr),
    admission_type_id         SMALLINT REFERENCES admission_type_lookup (id),
    discharge_disposition_id  SMALLINT,
    admission_source_id       SMALLINT,
    time_in_hospital          SMALLINT NOT NULL,
    number_outpatient         SMALLINT NOT NULL DEFAULT 0,
    number_emergency          SMALLINT NOT NULL DEFAULT 0,
    number_inpatient          SMALLINT NOT NULL DEFAULT 0
);

-- ─── Horizontal Fragments of Admissions ──────────────────────────────────────
-- Fragment 1 — Emergency  (admission_type_id = 1)
CREATE TABLE IF NOT EXISTS admissions_emergency (
    encounter_id              BIGINT   PRIMARY KEY,
    patient_nbr               BIGINT   NOT NULL REFERENCES patients (patient_nbr),
    admission_type_id         SMALLINT NOT NULL DEFAULT 1
                                       CHECK (admission_type_id = 1),
    discharge_disposition_id  SMALLINT,
    admission_source_id       SMALLINT,
    time_in_hospital          SMALLINT NOT NULL,
    number_outpatient         SMALLINT NOT NULL DEFAULT 0,
    number_emergency          SMALLINT NOT NULL DEFAULT 0,
    number_inpatient          SMALLINT NOT NULL DEFAULT 0
);

-- Fragment 2 — Urgent  (admission_type_id = 2)
CREATE TABLE IF NOT EXISTS admissions_urgent (
    encounter_id              BIGINT   PRIMARY KEY,
    patient_nbr               BIGINT   NOT NULL REFERENCES patients (patient_nbr),
    admission_type_id         SMALLINT NOT NULL DEFAULT 2
                                       CHECK (admission_type_id = 2),
    discharge_disposition_id  SMALLINT,
    admission_source_id       SMALLINT,
    time_in_hospital          SMALLINT NOT NULL,
    number_outpatient         SMALLINT NOT NULL DEFAULT 0,
    number_emergency          SMALLINT NOT NULL DEFAULT 0,
    number_inpatient          SMALLINT NOT NULL DEFAULT 0
);

-- Fragment 3 — Elective  (admission_type_id = 3)
CREATE TABLE IF NOT EXISTS admissions_elective (
    encounter_id              BIGINT   PRIMARY KEY,
    patient_nbr               BIGINT   NOT NULL REFERENCES patients (patient_nbr),
    admission_type_id         SMALLINT NOT NULL DEFAULT 3
                                       CHECK (admission_type_id = 3),
    discharge_disposition_id  SMALLINT,
    admission_source_id       SMALLINT,
    time_in_hospital          SMALLINT NOT NULL,
    number_outpatient         SMALLINT NOT NULL DEFAULT 0,
    number_emergency          SMALLINT NOT NULL DEFAULT 0,
    number_inpatient          SMALLINT NOT NULL DEFAULT 0
);

-- Fragment 4 — Other / Unknown  (admission_type_id NOT IN (1,2,3) or NULL)
CREATE TABLE IF NOT EXISTS admissions_other (
    encounter_id              BIGINT   PRIMARY KEY,
    patient_nbr               BIGINT   NOT NULL REFERENCES patients (patient_nbr),
    admission_type_id         SMALLINT CHECK (admission_type_id IS NULL
                                          OR admission_type_id NOT IN (1, 2, 3)),
    discharge_disposition_id  SMALLINT,
    admission_source_id       SMALLINT,
    time_in_hospital          SMALLINT NOT NULL,
    number_outpatient         SMALLINT NOT NULL DEFAULT 0,
    number_emergency          SMALLINT NOT NULL DEFAULT 0,
    number_inpatient          SMALLINT NOT NULL DEFAULT 0
);

-- Indexes on all fragment tables for join/query performance
CREATE INDEX IF NOT EXISTS idx_adm_emrg_patient ON admissions_emergency (patient_nbr);
CREATE INDEX IF NOT EXISTS idx_adm_urgn_patient  ON admissions_urgent   (patient_nbr);
CREATE INDEX IF NOT EXISTS idx_adm_elec_patient  ON admissions_elective (patient_nbr);
CREATE INDEX IF NOT EXISTS idx_adm_othr_patient  ON admissions_other    (patient_nbr);

-- ─── Reconstruction View ──────────────────────────────────────────────────────
-- UNION ALL across all four fragments reconstitutes the full logical table.
CREATE OR REPLACE VIEW admissions_view AS
    SELECT *, 'emergency' AS fragment FROM admissions_emergency
    UNION ALL
    SELECT *, 'urgent'    AS fragment FROM admissions_urgent
    UNION ALL
    SELECT *, 'elective'  AS fragment FROM admissions_elective
    UNION ALL
    SELECT *, 'other'     AS fragment FROM admissions_other;
