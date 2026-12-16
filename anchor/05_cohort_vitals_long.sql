--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Vitals long table: every encounter of a cohort patient with at least one
-- recorded blood pressure, BMI or weight value. Height is kept as the raw
-- string of the export. Erroneous encounter types are filtered by the steps
-- that read this table, not here.
-- Inputs:  ${SOURCE_DATASET}.encounters, ${WORK_DATASET}.cohort_base
-- Output:  ${WORK_DATASET}.cohort_vitals_long

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_vitals_long` AS
SELECT e.pat_map_id, e.pat_enc_csn_id, e.contact_date, e.enc_type, e.pt_class, e.appt_type,
  e.bp_systolic, e.bp_diastolic, CAST(e.bmi AS FLOAT64) AS bmi, e.weight, e.height, e.pulse, e.dept_id
FROM `${PROJECT_ID}.${SOURCE_DATASET}.encounters` e
INNER JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_base` c ON e.pat_map_id = c.pat_map_id
WHERE e.contact_date IS NOT NULL
  AND (e.bp_systolic IS NOT NULL OR e.bp_diastolic IS NOT NULL OR e.bmi IS NOT NULL OR e.weight IS NOT NULL);
