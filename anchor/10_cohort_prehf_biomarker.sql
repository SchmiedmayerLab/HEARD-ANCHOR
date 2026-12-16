--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Ambulatory pre-heart-failure biomarker positivity per patient, over the
-- whole record. Only outpatient results count. NT-proBNP is read in pg/mL
-- and manual entries are excluded;
-- high-sensitivity troponin T and I are read in ng/L only, which is what
-- separates the high-sensitivity assays from the standard ones. The troponin
-- thresholds are sex specific; where sex is unknown the higher threshold
-- applies, which is the conservative choice.
-- Inputs:  ${SOURCE_DATASET}.lab_result, ${WORK_DATASET}.cohort_sex
-- Output:  ${WORK_DATASET}.cohort_prehf_biomarker

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_prehf_biomarker` AS
WITH bm AS (
  SELECT l.pat_map_id, l.ord_num_value AS v,
    CASE
      WHEN (l.loinc_code='33762-6' OR REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'pro.?bnp'))
           AND LOWER(COALESCE(l.reference_unit,'')) LIKE 'pg/m%'
           AND NOT REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'manual entry') THEN 'ntprobnp'
      WHEN l.loinc_code IN ('67151-1','6598-7') AND LOWER(COALESCE(l.reference_unit,'')) = 'ng/l' THEN 'hs_tnt'
      WHEN (l.loinc_code='89579-7' OR REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'high.?sens|highly sensitive'))
           AND LOWER(COALESCE(l.reference_unit,'')) = 'ng/l' THEN 'hs_tni'
      ELSE NULL END AS bm_type
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.lab_result` l
  WHERE LOWER(COALESCE(l.ordering_mode,'')) = 'outpatient' AND l.ord_num_value IS NOT NULL AND l.result_time IS NOT NULL )
SELECT bm.pat_map_id,
  MAX(IF(bm.bm_type='ntprobnp' AND bm.v >= 125, 1, 0)) AS prehf_ntprobnp_pos,
  MAX(IF(bm.bm_type='hs_tnt'  AND bm.v >= IF(s.sex='F',14,22), 1, 0)) AS prehf_hstnt_pos,
  MAX(IF(bm.bm_type='hs_tni'  AND bm.v >= IF(s.sex='F',10,12), 1, 0)) AS prehf_hstni_pos,
  MAX(1) AS has_ambulatory_biomarker
FROM bm LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_sex` s USING (pat_map_id)
WHERE bm.bm_type IS NOT NULL GROUP BY 1;
