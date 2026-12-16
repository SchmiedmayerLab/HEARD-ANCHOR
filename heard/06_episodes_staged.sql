--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Staged episodes: one row per episode with its time span, message counts,
-- whether both directions are present, and the stage of the patient in the
-- calendar year of the episode from the year layer. Episodes that start
-- before the first year of the year layer cannot be staged and are left out;
-- an episode is included in the corpus when its patient carries a stage from
-- 0 to 4 in that year.
-- Inputs:  ${WORK_DATASET}.episodes, ${WORK_DATASET}.cohort_ckm_staged_by_year
-- Output:  ${WORK_DATASET}.episodes_staged

CREATE OR REPLACE TABLE
  `${PROJECT_ID}.${WORK_DATASET}.episodes_staged` AS
WITH episode_grain AS (
  SELECT
    final_episode_id,
    ANY_VALUE(pat_map_id) AS pat_map_id,
    MIN(thread_start)     AS episode_start,
    MAX(thread_end)       AS episode_end,
    COUNT(*)              AS n_threads,
    SUM(n_messages)       AS n_messages,
    SUM(n_patient_msgs)   AS n_patient_msgs,
    SUM(n_provider_msgs)  AS n_provider_msgs
  FROM `${PROJECT_ID}.${WORK_DATASET}.episodes`
  GROUP BY final_episode_id
)
SELECT
  e.final_episode_id,
  e.pat_map_id,
  e.episode_start,
  e.episode_end,
  EXTRACT(YEAR FROM e.episode_start)                       AS episode_year,
  e.n_threads, e.n_messages, e.n_patient_msgs, e.n_provider_msgs,
  IF(e.n_patient_msgs > 0 AND e.n_provider_msgs > 0, 1, 0) AS both_directions,
  s.ckm_stage,
  s.stage_4ab,
  s.has_codable_data,
  IF(s.ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4'), 1, 0) AS episode_included
FROM episode_grain e
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged_by_year` s
  ON s.pat_map_id  = e.pat_map_id
 AND s.anchor_year = EXTRACT(YEAR FROM e.episode_start)
WHERE e.episode_start >= '${YEAR_START}-01-01';
