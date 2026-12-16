--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Atrial fibrillation and kidney failure per patient, read directly from the
-- diagnosis table without a date anchor: the flags cover the whole record,
-- including diagnoses without a recorded date. The staging layer uses them
-- for the clinical cardiovascular disease and kidney failure criteria.
-- Inputs:  ${SOURCE_DATASET}.diagnosis
-- Output:  ${WORK_DATASET}.cohort_dx_lifetime

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_dx_lifetime` AS
SELECT pat_map_id,
  MAX(IF(REGEXP_CONTAINS(icd10, r'^I48'), 1, 0)) AS dx_cvd_atrial_fibrillation,
  MAX(IF(icd10 IN ('N18.5','N18.6'), 1, 0))      AS dx_ckd_kidney_failure
FROM `${PROJECT_ID}.${SOURCE_DATASET}.diagnosis`
WHERE REGEXP_CONTAINS(icd10, r'^I48') OR icd10 IN ('N18.5','N18.6')
GROUP BY pat_map_id;
