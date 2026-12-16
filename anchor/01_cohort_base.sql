--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Cohort base: valid, living adult patients with at least one portal message.
-- Inputs:  ${SOURCE_DATASET}.patients, ${SOURCE_DATASET}.messaging
-- Output:  ${WORK_DATASET}.cohort_base, one row per patient with the
--          demographic attributes of the export, the patient-level BMI of
--          the export and the race-specific BMI threshold.

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_base` AS
WITH messaging_patients AS (
  SELECT DISTINCT pat_map_id
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.messaging`
  WHERE pat_map_id IS NOT NULL
)
SELECT
  p.pat_map_id,
  DATE_DIFF(CURRENT_DATE(), DATE(p.birth_date), YEAR) AS age_years,
  p.birth_date, p.legal_sex, p.sex_assigned_at_birth, p.gender,
  p.canonical_race, p.canonical_ethnicity, p.ethnic_background,
  CASE WHEN p.canonical_race = 'Asian' THEN 23.0 ELSE 25.0 END AS bmi_threshold_stage1,
  p.bmi AS recent_bmi, p.recent_ht_in_cms, p.recent_wt_in_kgs, p.recent_conf_enc,
  p.deceased, p.death_date, p.intrptr_needed_yn, p.language,
  CASE WHEN p.canonical_race = 'Unknown' THEN 1 ELSE 0 END AS race_unknown_flag
FROM `${PROJECT_ID}.${SOURCE_DATASET}.patients` p
INNER JOIN messaging_patients mp ON p.pat_map_id = mp.pat_map_id
WHERE p.is_valid_pat_yn = 'Y'
  AND p.birth_date IS NOT NULL
  AND DATE_DIFF(CURRENT_DATE(), DATE(p.birth_date), YEAR) >= 18
  AND (p.deceased IS NULL OR p.deceased NOT IN ('Y','Yes'));
