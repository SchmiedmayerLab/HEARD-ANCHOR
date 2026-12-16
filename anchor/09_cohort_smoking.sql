--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Current cigarette smoking per patient, an input to the risk score. The
-- primary source is the most recent consolidated tobacco-use status; the
-- flowsheet smoking question serves as a backup, and a nicotine dependence
-- diagnosis is carried alongside. Patients with no documentation count as
-- non-smokers, which is the convention of the published risk equations.
-- Inputs:  ${SOURCE_DATASET}.smartform, ${SOURCE_DATASET}.flowsheet,
--          ${SOURCE_DATASET}.diagnosis, ${WORK_DATASET}.cohort_base
-- Output:  ${WORK_DATASET}.cohort_smoking

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_smoking` AS
WITH
status AS (
  SELECT pat_map_id, ARRAY_AGG(LOWER(smrtdta_elem_value) ORDER BY cur_value_datetime DESC LIMIT 1)[OFFSET(0)] AS last_status
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.smartform`
  WHERE concept_name='SOCIAL HISTORY - DRUG/ALCOHOL - TOBACCO USE - SMOKER - VAPING STATUS'
    AND smrtdta_elem_value IS NOT NULL AND cur_value_datetime IS NOT NULL GROUP BY 1),
fs AS (
  SELECT pat_map_id, MAX(IF(REGEXP_CONTAINS(LOWER(meas_value), r'^yes|current|every day|some day'),1,0)) AS cur
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.flowsheet`
  WHERE LOWER(row_disp_name)='are you a smoker?' GROUP BY 1),
f17 AS (
  SELECT DISTINCT pat_map_id, 1 AS dx FROM `${PROJECT_ID}.${SOURCE_DATASET}.diagnosis`
  WHERE REGEXP_CONTAINS(icd10, r'^F17'))
SELECT b.pat_map_id,
  IF( REGEXP_CONTAINS(COALESCE(st.last_status,''), r'current every day|current some day') OR COALESCE(fs.cur,0)=1, 1, 0) AS current_smoker,
  COALESCE(f17.dx,0) AS f17_dependence_ever,
  IF(st.pat_map_id IS NOT NULL OR fs.pat_map_id IS NOT NULL, 1, 0) AS smoking_documented
FROM (SELECT DISTINCT pat_map_id FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_base`) b
LEFT JOIN status st USING (pat_map_id) LEFT JOIN fs USING (pat_map_id) LEFT JOIN f17 USING (pat_map_id);
