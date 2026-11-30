-- =============================================================================
-- SITE 2 — Diagnosis & Medication Data
-- Vertical fragment:  all clinical-decision columns for an encounter
-- Contains replicas of Site-1 lookup and patient demographics (read-only copies)
-- =============================================================================

-- ─── Replicated: Admission Type Lookup (read-only copy from Site 1) ──────────
CREATE TABLE IF NOT EXISTS replicated_admission_type_lookup (
    id             SMALLINT    PRIMARY KEY,
    description    VARCHAR(60) NOT NULL,
    replicated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ─── Replicated: Patient Demographics (read-only copy from Site 1) ───────────
CREATE TABLE IF NOT EXISTS replicated_patients (
    patient_nbr   BIGINT       PRIMARY KEY,
    race          VARCHAR(25),
    gender        VARCHAR(10)  NOT NULL,
    age           VARCHAR(10)  NOT NULL,
    replicated_at TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rep_patients_age    ON replicated_patients (age);
CREATE INDEX IF NOT EXISTS idx_rep_patients_gender ON replicated_patients (gender);

-- ─── Diagnoses & Medications ─────────────────────────────────────────────────
-- Grain: one row per encounter_id
-- Medication columns store categorical values: 'No' | 'Steady' | 'Up' | 'Down'
CREATE TABLE IF NOT EXISTS diagnoses_medications (
    encounter_id               BIGINT      PRIMARY KEY,

    -- Diagnoses (ICD-9 codes as strings)
    diag_1                     VARCHAR(10),
    diag_2                     VARCHAR(10),
    diag_3                     VARCHAR(10),
    number_diagnoses           SMALLINT    NOT NULL,

    -- ── Medications (23 columns) ────────────────────────────────────────────
    metformin                  VARCHAR(10),
    repaglinide                VARCHAR(10),
    nateglinide                VARCHAR(10),
    chlorpropamide             VARCHAR(10),
    glimepiride                VARCHAR(10),
    acetohexamide              VARCHAR(10),
    glipizide                  VARCHAR(10),
    glyburide                  VARCHAR(10),
    tolbutamide                VARCHAR(10),
    pioglitazone               VARCHAR(10),
    rosiglitazone              VARCHAR(10),
    acarbose                   VARCHAR(10),
    miglitol                   VARCHAR(10),
    troglitazone               VARCHAR(10),
    tolazamide                 VARCHAR(10),
    examide                    VARCHAR(10),
    citoglipton                VARCHAR(10),
    insulin                    VARCHAR(10),
    glyburide_metformin        VARCHAR(10),   -- CSV: glyburide-metformin
    glipizide_metformin        VARCHAR(10),   -- CSV: glipizide-metformin
    glimepiride_pioglitazone   VARCHAR(10),   -- CSV: glimepiride-pioglitazone
    metformin_rosiglitazone    VARCHAR(10),   -- CSV: metformin-rosiglitazone
    metformin_pioglitazone     VARCHAR(10),   -- CSV: metformin-pioglitazone

    -- ── Outcome flags ───────────────────────────────────────────────────────
    change                     VARCHAR(5)  NOT NULL,   -- 'Ch' | 'No'
    diabetes_med               VARCHAR(5)  NOT NULL    -- 'Yes' | 'No'
);

CREATE INDEX IF NOT EXISTS idx_diagmed_diag1 ON diagnoses_medications (diag_1);
