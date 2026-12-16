--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Inputs for the cardiovascular risk equations, one row per cohort patient,
-- taken from the whole record: the most recent laboratory values, the most
-- recent plausible blood pressure and BMI of the encounters with the patient
-- record as a BMI fallback, treatment flags from any medication order of the
-- class, diabetes from diagnosis, HbA1c or antidiabetic treatment, and age
-- at the time the pipeline runs. Rows with missing components stay in the
-- table; the risk computation decides what is computable.
-- Inputs:  ${WORK_DATASET}.cohort_base, cohort_sex, cohort_smoking,
--          cohort_lab_panel, cohort_vitals_long, cohort_med_long,
--          cohort_dx_long, ${SOURCE_DATASET}.patients
-- Output:  ${WORK_DATASET}.cohort_prevent_input

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_prevent_input` AS
WITH
lab_recent AS (
  SELECT pat_map_id, ckm_lab, ARRAY_AGG(ord_num_value ORDER BY result_time DESC LIMIT 1)[OFFSET(0)] AS v
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_lab_panel`
  WHERE ckm_lab IN ('tc','hdl','egfr','hba1c','uacr') AND ord_num_value IS NOT NULL GROUP BY 1,2),
labs AS (
  SELECT pat_map_id, MAX(IF(ckm_lab='tc',v,NULL)) AS total_c, MAX(IF(ckm_lab='hdl',v,NULL)) AS hdl_c,
    MAX(IF(ckm_lab='egfr',v,NULL)) AS egfr, MAX(IF(ckm_lab='hba1c',v,NULL)) AS hba1c, MAX(IF(ckm_lab='uacr',v,NULL)) AS uacr
  FROM lab_recent GROUP BY 1),
vitals AS (
  SELECT pat_map_id,
    (ARRAY_AGG(IF(bp_systolic BETWEEN 70 AND 250, bp_systolic, NULL) IGNORE NULLS ORDER BY contact_date DESC LIMIT 1))[SAFE_OFFSET(0)] AS sbp,
    (ARRAY_AGG(IF(CAST(bmi AS FLOAT64) BETWEEN 10 AND 80, CAST(bmi AS FLOAT64), NULL) IGNORE NULLS ORDER BY contact_date DESC LIMIT 1))[SAFE_OFFSET(0)] AS bmi_enc
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_vitals_long`
  WHERE enc_type NOT IN ('Erroneous Encounter','Erroneous Telephone Encounter') GROUP BY 1),
pbmi AS (SELECT pat_map_id, MAX(bmi) AS bmi_pat FROM `${PROJECT_ID}.${SOURCE_DATASET}.patients` GROUP BY 1),
meds AS (
  SELECT pat_map_id, MAX(IF(ckm_med_class='antihypertensive',1,0)) AS bp_tx,
    MAX(IF(ckm_med_class='lipid_lowering' AND REGEXP_CONTAINS(LOWER(COALESCE(med_description,'')), r'statin'),1,0)) AS statin,
    MAX(IF(ckm_med_class='antidiabetic',1,0)) AS antidiab
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_med_long` GROUP BY 1),
dmdx AS (SELECT DISTINCT pat_map_id, 1 AS dm_dx FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_dx_long`
         WHERE ckm_category IN ('RISK_type2_diabetes','INFO_t1d'))
SELECT b.pat_map_id, b.age_years AS age,
  CASE WHEN s.sex='F' THEN 'female' WHEN s.sex='M' THEN 'male' END AS sex,
  v.sbp, COALESCE(m.bp_tx,0)=1 AS bp_tx, l.total_c, l.hdl_c, l.egfr, COALESCE(m.statin,0)=1 AS statin,
  (COALESCE(d.dm_dx,0)=1 OR l.hba1c >= 6.5 OR COALESCE(m.antidiab,0)=1) AS dm,
  COALESCE(sm.current_smoker,0)=1 AS smoking, COALESCE(v.bmi_enc, pb.bmi_pat) AS bmi, l.uacr, l.hba1c
FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_base` b
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_sex` s USING (pat_map_id)
LEFT JOIN labs l USING (pat_map_id) LEFT JOIN vitals v USING (pat_map_id) LEFT JOIN pbmi pb USING (pat_map_id)
LEFT JOIN meds m USING (pat_map_id) LEFT JOIN dmdx d USING (pat_map_id)
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_smoking` sm USING (pat_map_id);
