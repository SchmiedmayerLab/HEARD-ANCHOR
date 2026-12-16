--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Diagnosis long table: every diagnosis row of a cohort patient whose ICD-10
-- code belongs to the CKM code set, labelled with a ckm_category. The label
-- names the clinical finding, not a stage: CVD_* is clinical cardiovascular
-- disease, CKD_* is kidney disease by severity, RISK_* is a cardiometabolic
-- risk factor and INFO_* is recorded for description only. Mapping findings
-- to stages is the task of the staging steps that read this table.
-- Inputs:  ${SOURCE_DATASET}.diagnosis, ${WORK_DATASET}.cohort_base
-- Output:  ${WORK_DATASET}.cohort_dx_long

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_dx_long` AS
SELECT d.pat_map_id, d.icd10, d.dx_name, d.noted_date, d.start_date, d.resolved_date, d.end_date,
  d.problem_status, d.chronic,
  CASE
    WHEN d.icd10 = 'N18.4'                                                      THEN 'CKD_g4'
    WHEN d.icd10 IN ('N18.5','N18.6')                                          THEN 'CKD_kidney_failure'
    WHEN d.icd10 LIKE 'Z99.2%'                                                  THEN 'CKD_dialysis'
    WHEN d.icd10 LIKE 'Z94.0%'                                                  THEN 'CKD_transplant'
    WHEN REGEXP_CONTAINS(d.icd10, r'^I2[0-5]')                                  THEN 'CVD_ihd'
    WHEN REGEXP_CONTAINS(d.icd10, r'^I50')                                      THEN 'CVD_heart_failure'
    WHEN REGEXP_CONTAINS(d.icd10, r'^I6[0-9]')                                  THEN 'CVD_stroke'
    WHEN REGEXP_CONTAINS(d.icd10, r'^I70\.2|^I73\.9')                         THEN 'CVD_pad'
    WHEN d.icd10 LIKE 'Z95.1%' OR d.icd10 LIKE 'Z95.5%' OR d.icd10 LIKE 'Z98.61%' THEN 'CVD_revascularization'
    WHEN REGEXP_CONTAINS(d.icd10, r'^I48')                                      THEN 'CVD_atrial_fibrillation'
    WHEN REGEXP_CONTAINS(d.icd10, r'^O09|^Z33|^Z34')                            THEN 'INFO_pregnancy'
    WHEN REGEXP_CONTAINS(d.icd10, r'^I1[0-5]')                                  THEN 'RISK_hypertension'
    WHEN REGEXP_CONTAINS(d.icd10, r'^E11')                                      THEN 'RISK_type2_diabetes'
    WHEN REGEXP_CONTAINS(d.icd10, r'^E78\.[12]')                               THEN 'RISK_hypertriglyceridemia'
    WHEN REGEXP_CONTAINS(d.icd10, r'^E78')                                      THEN 'INFO_dyslipidemia_other'
    WHEN d.icd10 LIKE 'E88.81%'                                                 THEN 'RISK_metabolic_syndrome'
    WHEN d.icd10 IN ('K76.0','K75.81','K76.81')                                 THEN 'INFO_masld'
    WHEN d.icd10 IN ('N18.1','N18.2','N18.3','N18.30','N18.31','N18.32')        THEN 'CKD_moderate'
    WHEN REGEXP_CONTAINS(d.icd10, r'^R73')                                      THEN 'RISK_prediabetes'
    WHEN d.icd10 = 'E66.3'                                                      THEN 'RISK_overweight'
    WHEN REGEXP_CONTAINS(d.icd10, r'^E66')                                      THEN 'RISK_obesity'
    WHEN REGEXP_CONTAINS(d.icd10, r'^E10')                                      THEN 'INFO_t1d'
    WHEN REGEXP_CONTAINS(d.icd10, r'^F17|^Z72\.0')                             THEN 'INFO_tobacco'
    WHEN d.icd10 LIKE 'G47.3%'                                                  THEN 'INFO_sleep_apnea'
    ELSE NULL
  END AS ckm_category
FROM `${PROJECT_ID}.${SOURCE_DATASET}.diagnosis` d
INNER JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_base` c ON d.pat_map_id = c.pat_map_id
WHERE d.icd10 IS NOT NULL AND (
    REGEXP_CONTAINS(d.icd10, r'^(E66|E11|E10|E78|E88\.81|I1[0-5]|I2[0-5]|I48|I50|I6[0-9]|I70\.2|I73\.9|R73|N18|F17|G47\.3|O09)')
 OR d.icd10 LIKE 'Z99.2%' OR d.icd10 LIKE 'Z94.0%' OR d.icd10 LIKE 'Z33%' OR d.icd10 LIKE 'Z34%'
 OR d.icd10 LIKE 'Z95.1%' OR d.icd10 LIKE 'Z95.5%' OR d.icd10 LIKE 'Z98.61%' OR d.icd10 LIKE 'Z72.0%'
 OR d.icd10 IN ('K76.0','K75.81','K76.81'));
