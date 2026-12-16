--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Ambulatory pre-heart-failure biomarker positivity per patient and year:
-- the same biomarker typing and sex-specific thresholds as the patient-level
-- table, restricted to results within the 24-month window before each
-- annual anchor. Anchored on the result time.
-- Inputs:  ${WORK_DATASET}.cohort_analytic, cohort_sex,
--          ${SOURCE_DATASET}.lab_result
-- Output:  ${WORK_DATASET}.cohort_prehf_by_year

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_prehf_by_year` AS
WITH anchor_list AS (
  SELECT p.pat_map_id, y AS anchor_year, DATETIME(y,12,31,23,59,59) AS anchor_dt
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_analytic` p
  CROSS JOIN UNNEST(GENERATE_ARRAY(${YEAR_START}, ${YEAR_END})) AS y
),
bm AS (
  SELECT l.pat_map_id, l.ord_num_value AS v, l.result_time,
    CASE
      WHEN (l.loinc_code='33762-6' OR REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'pro.?bnp'))
           AND LOWER(COALESCE(l.reference_unit,'')) LIKE 'pg/m%'
           AND NOT REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'manual entry')
        THEN 'ntprobnp'
      WHEN l.loinc_code IN ('67151-1','6598-7')
           AND LOWER(COALESCE(l.reference_unit,'')) = 'ng/l'
        THEN 'hs_tnt'
      WHEN (l.loinc_code='89579-7' OR REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'high.?sens|highly sensitive'))
           AND LOWER(COALESCE(l.reference_unit,'')) = 'ng/l'
        THEN 'hs_tni'
      ELSE NULL
    END AS bm_type
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.lab_result` l
  WHERE LOWER(COALESCE(l.ordering_mode,'')) = 'outpatient'
    AND l.ord_num_value IS NOT NULL AND l.result_time IS NOT NULL
),
bm_year AS (
  SELECT a.pat_map_id, a.anchor_year, b.bm_type, b.v
  FROM anchor_list a
  JOIN bm b
    ON b.pat_map_id = a.pat_map_id AND b.bm_type IS NOT NULL
   AND b.result_time BETWEEN DATETIME_SUB(a.anchor_dt, INTERVAL 24 MONTH) AND a.anchor_dt
)
SELECT y.pat_map_id, y.anchor_year,
  MAX(IF(y.bm_type='ntprobnp' AND y.v >= 125, 1, 0))                       AS prehf_ntprobnp_pos,
  MAX(IF(y.bm_type='hs_tnt'  AND y.v >= IF(s.sex='F',14,22), 1, 0))        AS prehf_hstnt_pos,
  MAX(IF(y.bm_type='hs_tni'  AND y.v >= IF(s.sex='F',10,12), 1, 0))        AS prehf_hstni_pos,
  MAX(GREATEST(
      IF(y.bm_type='ntprobnp' AND y.v >= 125,1,0),
      IF(y.bm_type='hs_tnt'  AND y.v >= IF(s.sex='F',14,22),1,0),
      IF(y.bm_type='hs_tni'  AND y.v >= IF(s.sex='F',10,12),1,0)))         AS prehf_pos_year
FROM bm_year y
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_sex` s
  ON s.pat_map_id = y.pat_map_id
GROUP BY 1,2;
