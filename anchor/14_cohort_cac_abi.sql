--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Subclinical atherosclerosis per patient over the whole record, in two
-- tables. Coronary artery calcium: the highest Agatston score and a flag for
-- a score of 100 or more. Ankle-brachial index: the lowest index of either
-- leg and a flag for an index below 0.9, read only from the lower extremity
-- assessment rows that record the index and only where the cell holds a
-- single number from 0.2 to 2.0; coded claudication of the native arteries
-- is staged first as peripheral artery disease. Both flags are permanent
-- markers once they have been observed.
-- Inputs:  ${WORK_DATASET}.cohort_cac_reports, ${SOURCE_DATASET}.flowsheet
-- Output:  ${WORK_DATASET}.cohort_cac, cohort_abi

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_cac` AS
SELECT pat_map_id, MAX(agatston) AS cac_max, MAX(IF(agatston >= 100, 1, 0)) AS cac_ge100
FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_cac_reports`
GROUP BY pat_map_id;

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_abi` AS
WITH abi_rows AS (
  SELECT
    f.pat_map_id,
    f.recorded_time,
    SAFE_CAST(REGEXP_EXTRACT(f.meas_value, r'^\s*([0-9]*\.?[0-9]+)\s*$') AS FLOAT64) AS abi_value
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.flowsheet` f
  WHERE f.template = 'Lower Extremity Assessment'
    AND f.row_disp_name IN ('Right Ankle Brachial Index(ABI)',
                            'Left Ankle Brachial Index(ABI)')
),
abi_valid AS (
  SELECT
    pat_map_id,
    recorded_time,
    abi_value
  FROM abi_rows
  WHERE abi_value IS NOT NULL
    AND abi_value BETWEEN 0.2 AND 2.0
)
SELECT
  pat_map_id,
  MIN(abi_value)                                                        AS abi_min,
  MIN(IF(abi_value < 0.9, recorded_time, NULL))                         AS abi_low_first_time,
  MAX(IF(abi_value < 0.9, 1, 0))                                        AS abi_low,
  COUNT(*)                                                              AS abi_n_values
FROM abi_valid
GROUP BY pat_map_id;
