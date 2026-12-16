--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Inputs for the cardiovascular risk equations per patient and year. Each
-- component is taken from the 24-month window before the annual anchor: the
-- most recent laboratory values, the most recent plausible blood pressure and
-- BMI of the encounters, active medication orders of the class, and diabetes
-- from a diagnosis started before the anchor, HbA1c or antidiabetic treatment.
-- Age is computed at the anchor.
-- Inputs:  ${WORK_DATASET}.cohort_analytic, cohort_sex, cohort_smoking,
--          cohort_lab_panel, cohort_vitals_long, cohort_med_long,
--          cohort_dx_long, ${SOURCE_DATASET}.patients
-- Output:  ${WORK_DATASET}.cohort_prevent_input_by_year

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_prevent_input_by_year` AS
WITH
anchor_list AS (
  SELECT p.pat_map_id, y AS anchor_year, DATETIME(y,12,31,23,59,59) AS anchor_dt
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_analytic` p
  CROSS JOIN UNNEST(GENERATE_ARRAY(${YEAR_START}, ${YEAR_END})) AS y
),
lab_recent AS (
  SELECT a.pat_map_id, a.anchor_year, l.ckm_lab,
    ARRAY_AGG(l.ord_num_value ORDER BY l.result_time DESC LIMIT 1)[OFFSET(0)] AS v
  FROM anchor_list a
  JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_lab_panel` l
    ON l.pat_map_id=a.pat_map_id
   AND l.result_time BETWEEN DATETIME_SUB(a.anchor_dt, INTERVAL 24 MONTH) AND a.anchor_dt
  WHERE l.ckm_lab IN ('tc','hdl','egfr','hba1c','uacr') AND l.ord_num_value IS NOT NULL
  GROUP BY 1,2,3
),
labs AS (
  SELECT pat_map_id, anchor_year,
    MAX(IF(ckm_lab='tc',   v,NULL)) AS total_c, MAX(IF(ckm_lab='hdl', v,NULL)) AS hdl_c,
    MAX(IF(ckm_lab='egfr', v,NULL)) AS egfr,    MAX(IF(ckm_lab='hba1c',v,NULL)) AS hba1c,
    MAX(IF(ckm_lab='uacr', v,NULL)) AS uacr
  FROM lab_recent GROUP BY 1,2
),
vitals AS (
  SELECT a.pat_map_id, a.anchor_year,
    (ARRAY_AGG(IF(v.bp_systolic BETWEEN 70 AND 250, v.bp_systolic, NULL) IGNORE NULLS
               ORDER BY v.contact_date DESC LIMIT 1))[SAFE_OFFSET(0)] AS sbp,
    (ARRAY_AGG(IF(CAST(v.bmi AS FLOAT64) BETWEEN 10 AND 80, CAST(v.bmi AS FLOAT64), NULL) IGNORE NULLS
               ORDER BY v.contact_date DESC LIMIT 1))[SAFE_OFFSET(0)] AS bmi
  FROM anchor_list a
  JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_vitals_long` v
    ON v.pat_map_id=a.pat_map_id
   AND v.contact_date BETWEEN DATETIME_SUB(a.anchor_dt, INTERVAL 24 MONTH) AND a.anchor_dt
  WHERE v.enc_type NOT IN ('Erroneous Encounter','Erroneous Telephone Encounter')
  GROUP BY 1,2
),
meds AS (
  SELECT a.pat_map_id, a.anchor_year,
    MAX(IF(m.ckm_med_class='antihypertensive',1,0)) AS bp_tx,
    MAX(IF(m.ckm_med_class='lipid_lowering' AND REGEXP_CONTAINS(LOWER(COALESCE(m.med_description,'')), r'statin'),1,0)) AS statin,
    MAX(IF(m.ckm_med_class='antidiabetic',1,0)) AS antidiab
  FROM anchor_list a
  JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_med_long` m
    ON m.pat_map_id=a.pat_map_id
   AND m.order_time BETWEEN DATETIME_SUB(a.anchor_dt, INTERVAL 24 MONTH) AND a.anchor_dt
   AND (m.discon_time IS NULL OR m.discon_time > a.anchor_dt)
   AND (m.order_status IS NULL OR m.order_status NOT IN ('Canceled','Discontinued','Suspend'))
  GROUP BY 1,2
),
dmdx AS (
  SELECT a.pat_map_id, a.anchor_year, MAX(1) AS dm_dx
  FROM anchor_list a
  JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_dx_long` d
    ON d.pat_map_id=a.pat_map_id AND d.start_date <= a.anchor_dt
   AND d.ckm_category IN ('RISK_type2_diabetes','INFO_t1d')
  GROUP BY 1,2
)
SELECT
  a.pat_map_id, a.anchor_year,
  DATE_DIFF(DATE(a.anchor_dt), DATE(pt.birth_date), YEAR)                 AS age,
  CASE WHEN sx.sex='F' THEN 'female' WHEN sx.sex='M' THEN 'male' END      AS sex,
  v.sbp,
  COALESCE(md.bp_tx,0)=1                                                  AS bp_tx,
  l.total_c, l.hdl_c, l.egfr,
  COALESCE(md.statin,0)=1                                                 AS statin,
  (COALESCE(dd.dm_dx,0)=1 OR l.hba1c >= 6.5 OR COALESCE(md.antidiab,0)=1) AS dm,
  COALESCE(smk.current_smoker,0)=1                                        AS smoking,
  v.bmi, l.uacr, l.hba1c
FROM anchor_list a
JOIN `${PROJECT_ID}.${SOURCE_DATASET}.patients` pt USING (pat_map_id)
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_sex`     sx  USING (pat_map_id)
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_smoking` smk USING (pat_map_id)
LEFT JOIN labs   l  USING (pat_map_id, anchor_year)
LEFT JOIN vitals v  USING (pat_map_id, anchor_year)
LEFT JOIN meds   md USING (pat_map_id, anchor_year)
LEFT JOIN dmdx   dd USING (pat_map_id, anchor_year);
