--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Subclinical atherosclerosis per patient and year, in two tables: coronary
-- artery calcium from the reports, and the ankle-brachial index for the
-- patients of the analytic frame, with the row selection and value handling
-- of the patient-level file. A calcium score of 100 or more and an index
-- below 0.9 are permanent markers, so a patient is flagged in the year of the
-- first such scan or measurement and in every later year of the range.
-- Anchored on the scan date and the measurement time.
-- Inputs:  ${WORK_DATASET}.cohort_cac_reports, cohort_analytic,
--          ${SOURCE_DATASET}.flowsheet
-- Output:  ${WORK_DATASET}.cohort_cac_by_year, cohort_abi_by_year

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_cac_by_year` AS
WITH cac_pos AS (
  SELECT pat_map_id, MIN(EXTRACT(YEAR FROM scan_dt)) AS first_ge100_year
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_cac_reports`
  WHERE agatston >= 100 AND scan_dt IS NOT NULL
  GROUP BY pat_map_id
)
SELECT c.pat_map_id, y AS anchor_year, 1 AS cac_ge100_year
FROM cac_pos c
CROSS JOIN UNNEST(GENERATE_ARRAY(${YEAR_START}, ${YEAR_END})) AS y
WHERE y >= GREATEST(c.first_ge100_year, ${YEAR_START});

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_abi_by_year` AS
WITH abi_rows AS (
  SELECT
    f.pat_map_id,
    EXTRACT(YEAR FROM f.recorded_time)                                   AS meas_year,
    SAFE_CAST(REGEXP_EXTRACT(f.meas_value, r'^\s*([0-9]*\.?[0-9]+)\s*$') AS FLOAT64) AS abi_value
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.flowsheet` f
  WHERE f.template = 'Lower Extremity Assessment'
    AND f.row_disp_name IN ('Right Ankle Brachial Index(ABI)',
                            'Left Ankle Brachial Index(ABI)')
),
abi_first_low AS (
  SELECT
    pat_map_id,
    MIN(meas_year)                                                       AS first_low_year
  FROM abi_rows
  WHERE abi_value IS NOT NULL
    AND abi_value BETWEEN 0.2 AND 2.0
    AND abi_value < 0.9
  GROUP BY pat_map_id
),
patient_years AS (
  SELECT
    c.pat_map_id,
    anchor_year
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_analytic` c
  CROSS JOIN UNNEST(GENERATE_ARRAY(${YEAR_START}, ${YEAR_END})) AS anchor_year
)
SELECT
  py.pat_map_id,
  py.anchor_year,
  IF(fl.first_low_year IS NOT NULL AND py.anchor_year >= fl.first_low_year, 1, 0) AS abi_low_year,
  fl.first_low_year                                                      AS abi_low_first_year
FROM patient_years py
LEFT JOIN abi_first_low fl
  USING (pat_map_id);
