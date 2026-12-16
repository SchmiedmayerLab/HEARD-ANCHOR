--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Coronary artery calcium reports: every radiology report that is a calcium
-- scoring study by description or mentions an Agatston score, with the total
-- Agatston score extracted from the report text by an ordered set of
-- patterns, an explicit zero where the report states no calcification, and
-- the scan date taken from the first available procedure timestamp.
-- Inputs:  ${SOURCE_DATASET}.radiology
-- Output:  ${WORK_DATASET}.cohort_cac_reports

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_cac_reports` AS
WITH base AS (
  SELECT
    rad.pat_map_id,
    rad.pat_enc_csn_id,
    rad.description,
    rad.report,
    LOWER(rad.report) AS r,
    COALESCE(rad.proc_start_time, rad.result_time, rad.rpt_final_dttm, rad.ordering_date) AS scan_dt
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.radiology` AS rad
  WHERE rad.report IS NOT NULL
    AND (REGEXP_CONTAINS(LOWER(rad.description), r'calcium scor|coronary calcium|calcium scoring')
         OR REGEXP_CONTAINS(LOWER(rad.report), r'agatston'))
)
SELECT
  base.pat_map_id,
  base.pat_enc_csn_id,
  base.description,
  base.report,
  base.scan_dt,
  COALESCE(
    SAFE_CAST(REGEXP_EXTRACT(base.r, r'total\s+(?:\w+\s+){0,4}score\s*(?:\([^)]*\)\s*)?(?:is|of|equals|are|=|:)\s*(\d{1,4})') AS INT64),
    SAFE_CAST(REGEXP_EXTRACT(base.r, r'for the study\s+(?:is|was|=|:)?\s*(\d{1,4})') AS INT64),
    SAFE_CAST(REGEXP_EXTRACT(base.r, r'3d lab[^0-9]{0,25}(\d{1,4})') AS INT64),
    SAFE_CAST(REGEXP_EXTRACT(base.r, r'calcium score\s*=\s*(\d{1,4})') AS INT64),
    SAFE_CAST(REGEXP_EXTRACT(base.r, r'(?:calcium|calcification|agatston)\s*(?:score|units)?\s*(?:is|of|at|=)\s*(\d{1,4})') AS INT64),
    IF(REGEXP_CONTAINS(base.r, r'(?:total[^.]{0,30}score|calcium score)\s*(?:is|of|=|:)?\s*(?:0\b|zero)')
       OR REGEXP_CONTAINS(base.r, r'no (?:identifiable |significant )?(?:coronary |cardiac )?(?:artery )?calcif'), 0, NULL)
  ) AS agatston
FROM base;
