--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Index dates: one anchor date per cohort patient, the later of the most
-- recent confirmed encounter in the patient record and the last vitals
-- contact. Patients without either date receive the sentinel 1970-01-01,
-- which places their lookback window before any record. Every cohort patient
-- has one row.
-- Inputs:  ${WORK_DATASET}.cohort_base, ${WORK_DATASET}.cohort_vitals_long
-- Output:  ${WORK_DATASET}.cohort_index_dates

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_index_dates` AS
SELECT c.pat_map_id,
  GREATEST(COALESCE(c.recent_conf_enc, DATETIME '1970-01-01'),
           COALESCE(v_max.last_contact, DATETIME '1970-01-01')) AS index_date
FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_base` c
LEFT JOIN (SELECT pat_map_id, MAX(contact_date) AS last_contact
           FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_vitals_long` GROUP BY 1) v_max
  USING (pat_map_id);
