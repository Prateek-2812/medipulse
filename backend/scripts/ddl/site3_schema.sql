-- =============================================================================
-- SITE 3 — Laboratory & Clinical Data
-- Vertical fragment:  lab tests, procedures, outcome variable (readmitted)
-- Horizontal fragment: lab_clinical split into 3 parts by encounter_id range
--   Part 1: encounter_id <  200000
--   Part 2: encounter_id >= 200000 AND encounter_id < 350000
--   Part 3: encounter_id >= 350000
-- Also holds a replicated copy of the admission_type lookup from Site 1.
-- =============================================================================

-- ─── Replicated: Admission Type Lookup (read-only copy from Site 1) ──────────
CREATE TABLE IF NOT EXISTS replicated_admission_type_lookup (
    id             SMALLINT    PRIMARY KEY,
    description    VARCHAR(60) NOT NULL,
    replicated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ─── Lab & Clinical — LOGICAL table (schema reference, kept empty) ────────────
CREATE TABLE IF NOT EXISTS lab_clinical (
    encounter_id        BIGINT       PRIMARY KEY,
    num_lab_procedures  SMALLINT     NOT NULL,
    num_procedures      SMALLINT     NOT NULL,
    num_medications     SMALLINT     NOT NULL,
    max_glu_serum       VARCHAR(10),  -- 'None' | 'Norm' | '>200' | '>300'
    a1c_result          VARCHAR(10),  -- 'None' | 'Norm' | '>7'  | '>8'
    readmitted          VARCHAR(5)   NOT NULL,   -- '<30' | '>30' | 'NO'
    readmitted_30_days  BOOLEAN      NOT NULL    -- derived: TRUE when '<30'
);

-- ─── Horizontal Fragments ─────────────────────────────────────────────────────
-- Partition key: encounter_id range  (equal-width, ~148 k rows each at load time)

-- Fragment 1  (encounter_id < 200000)
CREATE TABLE IF NOT EXISTS lab_clinical_part1 (
    encounter_id        BIGINT       PRIMARY KEY
                                     CHECK (encounter_id < 200000),
    num_lab_procedures  SMALLINT     NOT NULL,
    num_procedures      SMALLINT     NOT NULL,
    num_medications     SMALLINT     NOT NULL,
    max_glu_serum       VARCHAR(10),
    a1c_result          VARCHAR(10),
    readmitted          VARCHAR(5)   NOT NULL,
    readmitted_30_days  BOOLEAN      NOT NULL
);

-- Fragment 2  (200000 <= encounter_id < 350000)
CREATE TABLE IF NOT EXISTS lab_clinical_part2 (
    encounter_id        BIGINT       PRIMARY KEY
                                     CHECK (encounter_id >= 200000
                                        AND encounter_id <  350000),
    num_lab_procedures  SMALLINT     NOT NULL,
    num_procedures      SMALLINT     NOT NULL,
    num_medications     SMALLINT     NOT NULL,
    max_glu_serum       VARCHAR(10),
    a1c_result          VARCHAR(10),
    readmitted          VARCHAR(5)   NOT NULL,
    readmitted_30_days  BOOLEAN      NOT NULL
);

-- Fragment 3  (encounter_id >= 350000)
CREATE TABLE IF NOT EXISTS lab_clinical_part3 (
    encounter_id        BIGINT       PRIMARY KEY
                                     CHECK (encounter_id >= 350000),
    num_lab_procedures  SMALLINT     NOT NULL,
    num_procedures      SMALLINT     NOT NULL,
    num_medications     SMALLINT     NOT NULL,
    max_glu_serum       VARCHAR(10),
    a1c_result          VARCHAR(10),
    readmitted          VARCHAR(5)   NOT NULL,
    readmitted_30_days  BOOLEAN      NOT NULL
);

-- ─── Indexes ─────────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_lc1_readmitted ON lab_clinical_part1 (readmitted_30_days);
CREATE INDEX IF NOT EXISTS idx_lc2_readmitted ON lab_clinical_part2 (readmitted_30_days);
CREATE INDEX IF NOT EXISTS idx_lc3_readmitted ON lab_clinical_part3 (readmitted_30_days);

CREATE INDEX IF NOT EXISTS idx_lc1_a1c ON lab_clinical_part1 (a1c_result);
CREATE INDEX IF NOT EXISTS idx_lc2_a1c ON lab_clinical_part2 (a1c_result);
CREATE INDEX IF NOT EXISTS idx_lc3_a1c ON lab_clinical_part3 (a1c_result);

-- ─── Reconstruction View ──────────────────────────────────────────────────────
CREATE OR REPLACE VIEW lab_clinical_view AS
    SELECT *, 1 AS part FROM lab_clinical_part1
    UNION ALL
    SELECT *, 2 AS part FROM lab_clinical_part2
    UNION ALL
    SELECT *, 3 AS part FROM lab_clinical_part3;
