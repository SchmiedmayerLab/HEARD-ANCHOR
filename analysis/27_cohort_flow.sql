--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- The cohort flow, step 1: one row per patient of the export with the conditions the flow counts.
--   has_message      any portal message
--   advice_request   a patient medical advice request among the messages
--   removed_deceased meets every condition of the cohort base except that the record is marked
--                    deceased
--   in_base          in the cohort base
--   codable          a stage from 0 to 4 at the index date
--   in_frame         in the analytic frame
--   stageable_year   a stage from 0 to 4 in at least one calendar year of the run
--   included_episode at least one included episode
-- 27_cohort_flow.py counts the steps from this table, exported once per run.
-- Inputs:  ${SOURCE_DATASET}.patients, ${SOURCE_DATASET}.messaging, ${WORK_DATASET}.cohort_base,
--          ${WORK_DATASET}.cohort_ckm_staged, ${WORK_DATASET}.cohort_analytic,
--          ${WORK_DATASET}.cohort_ckm_staged_by_year, ${WORK_DATASET}.episodes_staged
-- Output:  ${WORK_DATASET}.cohort_flow_patients

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_flow_patients` AS
WITH m AS (
  SELECT pat_map_id, LOGICAL_OR(message_type = 'Patient Medical Advice Request') AS advice_request
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.messaging`
  WHERE pat_map_id IS NOT NULL
  GROUP BY pat_map_id
),
p AS (
  SELECT pat_map_id,
    LOGICAL_OR(is_valid_pat_yn = 'Y' AND birth_date IS NOT NULL
               AND DATE_DIFF(CURRENT_DATE(), DATE(birth_date), YEAR) >= 18
               AND deceased IN ('Y','Yes')) AS adult_deceased
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.patients`
  WHERE pat_map_id IS NOT NULL
  GROUP BY pat_map_id
),
ids AS (
  SELECT pat_map_id FROM p UNION DISTINCT SELECT pat_map_id FROM m
)
SELECT i.pat_map_id,
  m.pat_map_id IS NOT NULL AS has_message,
  COALESCE(m.advice_request, FALSE) AS advice_request,
  COALESCE(p.adult_deceased, FALSE) AND m.pat_map_id IS NOT NULL AS removed_deceased,
  i.pat_map_id IN (SELECT pat_map_id FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_base`) AS in_base,
  i.pat_map_id IN (SELECT pat_map_id FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged`
                   WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')) AS codable,
  i.pat_map_id IN (SELECT pat_map_id FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_analytic`) AS in_frame,
  i.pat_map_id IN (SELECT pat_map_id FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged_by_year`
                   WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
                     AND anchor_year BETWEEN ${YEAR_START} AND ${YEAR_END}) AS stageable_year,
  i.pat_map_id IN (SELECT pat_map_id FROM `${PROJECT_ID}.${WORK_DATASET}.episodes_staged`
                   WHERE episode_included = 1) AS included_episode
FROM ids i
LEFT JOIN m USING (pat_map_id)
LEFT JOIN p USING (pat_map_id);
