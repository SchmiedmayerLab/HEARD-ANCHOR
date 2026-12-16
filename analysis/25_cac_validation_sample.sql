--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- The sample of coronary calcium reports for the validation of the score extraction in
-- anchor/13_cohort_cac_reports.sql. Reports are stratified by the extracted score: 160 or more,
-- 60 to 159 (the band around the threshold of 100, tested first), 1 to 59, exactly zero, and no
-- score although the report names an Agatston or calcium score; reports with neither are not
-- sampled. Within a stratum the quota is spread over six cells, three periods of the scan year
-- by the ten most frequent report descriptions against all others, in proportion to cell size
-- and with at least one report per cell, so the total lies slightly above the sum of the quotas.
-- Within a cell reports are ordered by a fingerprint of the encounter key and a fixed seed.
-- The statements after the draw give the draw per stratum, the reading sheet without the
-- extracted score, the key with it, and the reports per stratum in the frame, which are the
-- weights of 26_cac_validation.py.
-- Inputs:  ${WORK_DATASET}.cohort_cac_reports
-- Output:  ${WORK_DATASET}.cac_validation_sample, then four result sets

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cac_validation_sample` AS
WITH top10 AS (
  SELECT description
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_cac_reports`
  GROUP BY description ORDER BY COUNT(*) DESC LIMIT 10
),
tagged AS (
  SELECT
    r.pat_map_id, r.pat_enc_csn_id, r.description, r.report, r.scan_dt, r.agatston,
    EXTRACT(YEAR FROM r.scan_dt) AS yr,
    IF(t.description IS NULL, 'other', r.description) AS template_group,
    CASE
      WHEN EXTRACT(YEAR FROM r.scan_dt) <= 2016 THEN 'early_2010_2016'
      WHEN EXTRACT(YEAR FROM r.scan_dt) <= 2020 THEN 'mid_2017_2020'
      ELSE 'late_2021_2026'
    END AS year_group,
    CASE
      WHEN r.agatston IS NULL
       AND REGEXP_CONTAINS(LOWER(r.report), r'agatston|calcium score') THEN 'E_no_value_but_mentions'
      WHEN r.agatston IS NULL THEN 'X_no_value_no_mention'
      WHEN r.agatston BETWEEN 60 AND 159 THEN 'B_boundary_60_159'
      WHEN r.agatston >= 100 THEN 'A_at_or_above_100'
      WHEN r.agatston = 0 THEN 'D_exactly_zero'
      ELSE 'C_1_to_59'
    END AS stratum
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_cac_reports` r
  LEFT JOIN top10 t USING (description)
),
ranked AS (
  SELECT *,
    ROW_NUMBER() OVER (
      PARTITION BY stratum, year_group, IF(template_group = 'other', 'other', 'top10')
      ORDER BY FARM_FINGERPRINT(CONCAT(CAST(pat_enc_csn_id AS STRING), '|20260823'))
    ) AS rn,
    COUNT(*) OVER (
      PARTITION BY stratum, year_group, IF(template_group = 'other', 'other', 'top10')
    ) AS cell_n
  FROM tagged
  WHERE stratum != 'X_no_value_no_mention'
),
quota AS (
  SELECT 'A_at_or_above_100' AS stratum, 80 AS target UNION ALL
  SELECT 'B_boundary_60_159', 80 UNION ALL
  SELECT 'C_1_to_59', 40 UNION ALL
  SELECT 'D_exactly_zero', 30 UNION ALL
  SELECT 'E_no_value_but_mentions', 70
),
alloc AS (
  SELECT r.*, q.target,
    GREATEST(1, CAST(ROUND(q.target * r.cell_n /
      SUM(r.cell_n) OVER (PARTITION BY r.stratum)) AS INT64)) AS cell_quota
  FROM (SELECT DISTINCT stratum, year_group,
               IF(template_group = 'other', 'other', 'top10') AS tg, cell_n
        FROM ranked) r
  JOIN quota q USING (stratum)
)
SELECT
  FARM_FINGERPRINT(CONCAT(CAST(k.pat_enc_csn_id AS STRING), '|audit20260823')) AS audit_id,
  k.stratum, k.year_group, k.template_group, k.yr,
  k.pat_map_id, k.pat_enc_csn_id, k.description, k.scan_dt,
  k.agatston,
  LENGTH(k.report) AS report_chars,
  k.report
FROM ranked k
JOIN alloc a
  ON a.stratum = k.stratum AND a.year_group = k.year_group
 AND a.tg = IF(k.template_group = 'other', 'other', 'top10')
WHERE k.rn <= a.cell_quota;

SELECT stratum, COUNT(*) AS n,
  COUNT(DISTINCT template_group) AS templates,
  COUNTIF(year_group = 'early_2010_2016') AS early,
  COUNTIF(year_group = 'mid_2017_2020') AS mid,
  COUNTIF(year_group = 'late_2021_2026') AS late,
  MIN(agatston) AS min_score,
  MAX(agatston) AS max_score
FROM `${PROJECT_ID}.${WORK_DATASET}.cac_validation_sample`
GROUP BY stratum ORDER BY stratum;

SELECT audit_id, stratum, yr, description, report_chars, report
FROM `${PROJECT_ID}.${WORK_DATASET}.cac_validation_sample`
ORDER BY audit_id;

SELECT audit_id, stratum, agatston
FROM `${PROJECT_ID}.${WORK_DATASET}.cac_validation_sample`
ORDER BY audit_id;

SELECT
  CASE
    WHEN agatston IS NULL
     AND REGEXP_CONTAINS(LOWER(report), r'agatston|calcium score') THEN 'E_no_value_but_mentions'
    WHEN agatston IS NULL THEN 'X_no_value_no_mention'
    WHEN agatston BETWEEN 60 AND 159 THEN 'B_boundary_60_159'
    WHEN agatston >= 100 THEN 'A_at_or_above_100'
    WHEN agatston = 0 THEN 'D_exactly_zero'
    ELSE 'C_1_to_59'
  END AS stratum,
  COUNT(*) AS frame_n
FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_cac_reports`
GROUP BY stratum ORDER BY stratum;
