--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Resolved sex per patient, derived from the cohort spine: sex assigned at
-- birth where it is recorded, otherwise legal sex. Read by the sex-specific
-- biomarker thresholds and the risk equation inputs.
-- Inputs:  ${WORK_DATASET}.cohort_base
-- Output:  ${WORK_DATASET}.cohort_sex

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_sex` AS
SELECT pat_map_id,
  CASE WHEN LOWER(COALESCE(sex_assigned_at_birth, legal_sex)) IN ('female','f') THEN 'F'
       WHEN LOWER(COALESCE(sex_assigned_at_birth, legal_sex)) IN ('male','m')   THEN 'M'
       ELSE NULL END AS sex
FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_base`;
