--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Analytic frame: the patients every downstream analysis is run on. A patient
-- is in the frame if the record holds at least one patient medical advice
-- request through the portal and the staging assigned a stage from 0 to 4;
-- patients that could not be staged are not part of the frame. Stage 4 is
-- split into 4a and 4b, where 4b is clinical cardiovascular disease together
-- with kidney failure.
-- Inputs:  ${WORK_DATASET}.cohort_ckm_staged, ${SOURCE_DATASET}.messaging
-- Output:  ${WORK_DATASET}.cohort_analytic

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_analytic` AS
WITH pmr_patients AS (
  SELECT DISTINCT pat_map_id
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.messaging`
  WHERE pat_map_id IS NOT NULL AND message_type = 'Patient Medical Advice Request'
)
SELECT s.pat_map_id, s.ckm_stage,
  IF(s.ckm_stage='Stage_4' AND s.kidney_failure=1,'Stage_4b',
     IF(s.ckm_stage='Stage_4','Stage_4a', s.ckm_stage)) AS stage_4ab
FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged` s
INNER JOIN pmr_patients m USING (pat_map_id)
WHERE s.ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4');
