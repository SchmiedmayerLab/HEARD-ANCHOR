--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Year criteria: the criteria table evaluated once per patient and calendar
-- year of the analytic frame, at an anchor of 31 December, 23:59:59. Measured
-- values (BMI, blood pressure encounters, laboratory results, active
-- medication) use a 24-month lookback that ends at the anchor; diagnoses
-- count cumulatively up to the anchor by their start date. Besides the
-- criteria of the patient-level criteria table, this step also derives the
-- triglyceride criterion, the KDIGO risk grid, kidney failure and clinical
-- cardiovascular disease per year. No stage is assigned here; the year
-- staging step adds the annual staging inputs and assigns the stage.
-- Inputs:  ${WORK_DATASET}.cohort_analytic, cohort_base, cohort_dx_long,
--          cohort_vitals_long, cohort_lab_panel, cohort_med_long,
--          ${SOURCE_DATASET}.diagnosis
-- Output:  ${WORK_DATASET}.cohort_ckm_year_criteria

CREATE OR REPLACE TABLE
  `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_year_criteria` AS
WITH
anchor_list AS (
  SELECT p.pat_map_id, y AS anchor_year, DATETIME(y,12,31,23,59,59) AS anchor_dt
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_analytic` p
  CROSS JOIN UNNEST(GENERATE_ARRAY(${YEAR_START}, ${YEAR_END})) AS y
),
af_eskd AS (
  SELECT a.pat_map_id, a.anchor_year,
    COALESCE(MAX(IF(REGEXP_CONTAINS(d.icd10, r'^I48'),1,0)),0) AS dx_cvd_atrial_fibrillation,
    COALESCE(MAX(IF(d.icd10 IN ('N18.5','N18.6'),1,0)),0)      AS dx_ckd_kidney_failure
  FROM anchor_list a
  LEFT JOIN `${PROJECT_ID}.${SOURCE_DATASET}.diagnosis` d
    ON d.pat_map_id=a.pat_map_id AND d.start_date <= a.anchor_dt
   AND (REGEXP_CONTAINS(d.icd10,r'^I48') OR d.icd10 IN ('N18.5','N18.6'))
  GROUP BY 1,2
),
dx_flags AS (
  SELECT a.pat_map_id, a.anchor_year, a.anchor_dt,
    COALESCE(MAX(IF(d.ckm_category='CKD_g4',1,0)),0)                              AS dx_ckd_g4,
    COALESCE(MAX(IF(d.ckm_category='CKD_dialysis',1,0)),0)                        AS dx_ckd_dialysis,
    COALESCE(MAX(IF(d.ckm_category='CKD_transplant',1,0)),0)                      AS dx_ckd_transplant,
    COALESCE(MAX(IF(d.ckm_category='CVD_ihd',1,0)),0)                             AS dx_cvd_ihd,
    COALESCE(MAX(IF(d.ckm_category='CVD_heart_failure',1,0)),0)                   AS dx_cvd_heart_failure,
    COALESCE(MAX(IF(d.ckm_category='CVD_stroke',1,0)),0)                          AS dx_cvd_stroke,
    COALESCE(MAX(IF(d.ckm_category='CVD_pad',1,0)),0)                             AS dx_cvd_pad,
    COALESCE(MAX(IF(d.ckm_category='CVD_revascularization',1,0)),0)               AS dx_cvd_revascularization,
    COALESCE(MAX(IF(d.ckm_category='RISK_hypertension',1,0)),0)                   AS dx_htn,
    COALESCE(MAX(IF(d.ckm_category='RISK_type2_diabetes',1,0)),0)                 AS dx_t2d,
    COALESCE(MAX(IF(d.ckm_category='RISK_prediabetes',1,0)),0)                    AS dx_prediabetes,
    COALESCE(MAX(IF(d.ckm_category='RISK_hypertriglyceridemia',1,0)),0)           AS dx_hypertg,
    COALESCE(MAX(IF(d.ckm_category='CKD_moderate',1,0)),0)                        AS dx_ckd_moderate,
    COALESCE(MAX(IF(d.ckm_category='RISK_metabolic_syndrome',1,0)),0)             AS dx_mets,
    COALESCE(MAX(IF(d.ckm_category IN ('RISK_obesity','RISK_overweight'),1,0)),0) AS dx_obesity
  FROM anchor_list a
  LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_dx_long` d
    ON d.pat_map_id = a.pat_map_id AND d.start_date <= a.anchor_dt
  GROUP BY 1,2,3
),
bmi_ranked AS (
  SELECT a.pat_map_id, a.anchor_year, CAST(v.bmi AS FLOAT64) AS bmi_value,
         ROW_NUMBER() OVER (PARTITION BY a.pat_map_id, a.anchor_year
                            ORDER BY v.contact_date DESC, v.pat_enc_csn_id DESC) AS rn
  FROM anchor_list a
  JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_vitals_long` v
    ON v.pat_map_id=a.pat_map_id
   AND v.contact_date BETWEEN DATETIME_SUB(a.anchor_dt, INTERVAL 24 MONTH) AND a.anchor_dt
  WHERE v.bmi IS NOT NULL AND CAST(v.bmi AS FLOAT64) BETWEEN 10 AND 80
    AND v.enc_type NOT IN ('Erroneous Encounter','Erroneous Telephone Encounter')
),
bmi_flag AS (
  SELECT pat_map_id, anchor_year, MAX(IF(rn=1,bmi_value,NULL)) AS most_recent_bmi,
         MAX(bmi_value) AS max_bmi_in_window FROM bmi_ranked GROUP BY 1,2
),
bp_flag AS (
  SELECT a.pat_map_id, a.anchor_year, COUNT(DISTINCT v.pat_enc_csn_id) AS n_outpt_elevated_bp_encs
  FROM anchor_list a
  JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_vitals_long` v
    ON v.pat_map_id=a.pat_map_id
   AND v.contact_date BETWEEN DATETIME_SUB(a.anchor_dt, INTERVAL 24 MONTH) AND a.anchor_dt
  WHERE v.bp_systolic BETWEEN 70 AND 250 AND v.bp_diastolic BETWEEN 40 AND 150
    AND (v.bp_systolic>=130 OR v.bp_diastolic>=80) AND v.enc_type='Office Visit'
  GROUP BY 1,2
),
lab_in_window AS (
  SELECT a.pat_map_id, a.anchor_year, l.ckm_lab, l.ord_num_value, l.result_time,
         FARM_FINGERPRINT(TO_JSON_STRING(l)) AS lab_row_fp
  FROM anchor_list a
  JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_lab_panel` l
    ON l.pat_map_id=a.pat_map_id
   AND l.result_time BETWEEN DATETIME_SUB(a.anchor_dt, INTERVAL 24 MONTH) AND a.anchor_dt
  WHERE ( (l.ckm_lab='hba1c' AND l.ord_num_value BETWEEN 3.0 AND 20.0)
       OR (l.ckm_lab='triglycerides' AND l.ord_num_value BETWEEN 20 AND 5000)
       OR (l.ckm_lab='hdl' AND l.ord_num_value BETWEEN 5 AND 200)
       OR (l.ckm_lab='ldl' AND l.ord_num_value BETWEEN 5 AND 600)
       OR (l.ckm_lab='glucose' AND l.ord_num_value BETWEEN 20 AND 700)
       OR (l.ckm_lab='ogtt_2h' AND l.ord_num_value BETWEEN 20 AND 700)
       OR (l.ckm_lab='egfr' AND l.ord_num_value BETWEEN 1 AND 200 AND LOWER(l.reference_unit) LIKE 'ml/min/1.73%')
       OR (l.ckm_lab='uacr' AND l.ord_num_value BETWEEN 0 AND 5000) )
),
lab_ranked AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY pat_map_id,anchor_year,ckm_lab
                               ORDER BY result_time DESC, lab_row_fp DESC) AS rn FROM lab_in_window
),
lab_flag AS (
  SELECT pat_map_id, anchor_year,
    MAX(IF(ckm_lab='hba1c' AND rn=1, ord_num_value,NULL)) AS most_recent_hba1c,
    MAX(IF(ckm_lab='triglycerides' AND rn=1, ord_num_value,NULL)) AS most_recent_tg,
    MAX(IF(ckm_lab='hdl' AND rn=1, ord_num_value,NULL)) AS most_recent_hdl,
    MAX(IF(ckm_lab='ldl' AND rn=1, ord_num_value,NULL)) AS most_recent_ldl,
    MAX(IF(ckm_lab='glucose' AND rn=1, ord_num_value,NULL)) AS most_recent_glucose,
    MAX(IF(ckm_lab='ogtt_2h' AND rn=1, ord_num_value,NULL)) AS most_recent_ogtt_2h,
    MIN(IF(ckm_lab='egfr', ord_num_value,NULL)) AS min_egfr_in_window,
    MAX(IF(ckm_lab='uacr', ord_num_value,NULL)) AS max_uacr_in_window
  FROM lab_ranked GROUP BY 1,2
),
med_flag AS (
  SELECT a.pat_map_id, a.anchor_year,
    COALESCE(MAX(IF(m.ckm_med_class='antihypertensive',1,0)),0) AS med_antihtn,
    COALESCE(MAX(IF(m.ckm_med_class='antidiabetic',1,0)),0)     AS med_antidm,
    COALESCE(MAX(IF(m.ckm_med_class='lipid_lowering',1,0)),0)   AS med_lipid_lowering
  FROM anchor_list a
  LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_med_long` m
    ON m.pat_map_id=a.pat_map_id
   AND m.order_time BETWEEN DATETIME_SUB(a.anchor_dt, INTERVAL 24 MONTH) AND a.anchor_dt
   AND (m.discon_time IS NULL OR m.discon_time > a.anchor_dt)
   AND (m.order_status IS NULL OR m.order_status NOT IN ('Canceled','Discontinued','Suspend'))
  GROUP BY 1,2
),
assembled AS (
  SELECT dx.pat_map_id, dx.anchor_year, dx.anchor_dt,
    b.canonical_race, IF(b.canonical_race='Asian',23,25) AS bmi_threshold_stage1,
    dx.* EXCEPT (pat_map_id, anchor_year, anchor_dt),
    COALESCE(ae.dx_cvd_atrial_fibrillation,0) AS dx_cvd_atrial_fibrillation, COALESCE(ae.dx_ckd_kidney_failure,0) AS dx_ckd_kidney_failure,
    bmi.most_recent_bmi, bmi.max_bmi_in_window,
    COALESCE(bp.n_outpt_elevated_bp_encs,0) AS n_outpt_elevated_bp_encs,
    lab.most_recent_hba1c, lab.most_recent_tg, lab.most_recent_hdl, lab.most_recent_ldl,
    lab.most_recent_glucose, lab.most_recent_ogtt_2h, lab.min_egfr_in_window, lab.max_uacr_in_window,
    med.med_antihtn, med.med_antidm, med.med_lipid_lowering,
    b.sex_assigned_at_birth, b.legal_sex
  FROM dx_flags dx
  JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_base` b USING (pat_map_id)
  LEFT JOIN af_eskd ae USING (pat_map_id, anchor_year)
  LEFT JOIN bmi_flag bmi USING (pat_map_id, anchor_year)
  LEFT JOIN bp_flag  bp  USING (pat_map_id, anchor_year)
  LEFT JOIN lab_flag lab USING (pat_map_id, anchor_year)
  LEFT JOIN med_flag med USING (pat_map_id, anchor_year)
),
sig AS (
  SELECT *,
    CASE WHEN LOWER(COALESCE(sex_assigned_at_birth,legal_sex)) IN ('male','m') THEN 'M'
         WHEN LOWER(COALESCE(sex_assigned_at_birth,legal_sex)) IN ('female','f') THEN 'F' ELSE NULL END AS sex_norm,
    IF(dx_htn=1 OR med_antihtn=1 OR n_outpt_elevated_bp_encs>=2,1,0) AS s2_htn,
    IF(dx_t2d=1 OR med_antidm=1 OR most_recent_hba1c>=6.5 OR most_recent_glucose>=126 OR most_recent_ogtt_2h>=200,1,0) AS s2_t2d,
    IF(most_recent_tg>=150 OR dx_hypertg=1,1,0) AS s2_hypertg,
    IF( (min_egfr_in_window BETWEEN 45 AND 59 AND max_uacr_in_window>=300)
     OR (min_egfr_in_window BETWEEN 30 AND 44 AND max_uacr_in_window>=30)
     OR (min_egfr_in_window<30) OR dx_ckd_g4=1, 1,0) AS ckd_very_high,
    IF( (min_egfr_in_window>=60 AND max_uacr_in_window>=30)
     OR (min_egfr_in_window BETWEEN 45 AND 59 AND (max_uacr_in_window<300 OR max_uacr_in_window IS NULL))
     OR (min_egfr_in_window BETWEEN 30 AND 44 AND (max_uacr_in_window<30 OR max_uacr_in_window IS NULL))
     OR dx_ckd_moderate=1, 1,0) AS ckd_moderate_high,
    IF(min_egfr_in_window<15 OR dx_ckd_dialysis=1 OR dx_ckd_transplant=1 OR dx_ckd_kidney_failure=1,1,0) AS kidney_failure,
    IF(dx_cvd_ihd=1 OR dx_cvd_heart_failure=1 OR dx_cvd_stroke=1 OR dx_cvd_pad=1 OR dx_cvd_revascularization=1 OR dx_cvd_atrial_fibrillation=1,1,0) AS clinical_cvd,
    IF(most_recent_bmi>=bmi_threshold_stage1,1,0) AS s1_bmi,
    dx_obesity AS s1_obesity_dx,
    IF(most_recent_hba1c BETWEEN 5.7 AND 6.4 OR most_recent_glucose BETWEEN 100 AND 125
       OR most_recent_ogtt_2h BETWEEN 140 AND 199 OR dx_prediabetes=1,1,0) AS s1_dysglycemia
  FROM assembled
),
sig2 AS (
  SELECT *,
    IF(dx_mets=1 OR (
        IF(max_bmi_in_window>=30,1,0)
      + IF((most_recent_hdl<40 AND sex_norm='M') OR (most_recent_hdl<50 AND sex_norm='F'),1,0)
      + IF(most_recent_tg>=150 OR dx_hypertg=1,1,0)
      + IF(n_outpt_elevated_bp_encs>=2 OR dx_htn=1 OR med_antihtn=1,1,0)
      + IF(most_recent_glucose>=100 OR most_recent_hba1c>=5.7 OR dx_t2d=1 OR dx_prediabetes=1 OR med_antidm=1,1,0)
      >= 3),1,0) AS s2_metabolic_syndrome
  FROM sig
),
composite AS (
  SELECT *,
    GREATEST(s2_htn,s2_t2d,s2_hypertg,ckd_moderate_high,s2_metabolic_syndrome) AS s2_any,
    GREATEST(s1_bmi,s1_obesity_dx,s1_dysglycemia) AS s1_any,
    IF(most_recent_bmi IS NOT NULL OR most_recent_hba1c IS NOT NULL OR min_egfr_in_window IS NOT NULL
       OR most_recent_tg IS NOT NULL OR most_recent_hdl IS NOT NULL OR most_recent_glucose IS NOT NULL
       OR most_recent_ogtt_2h IS NOT NULL OR dx_htn=1 OR dx_t2d=1 OR dx_prediabetes=1 OR dx_hypertg=1
       OR dx_ckd_moderate=1 OR dx_mets=1 OR dx_obesity=1
       OR med_antihtn=1 OR med_antidm=1 OR med_lipid_lowering=1 OR n_outpt_elevated_bp_encs>0,1,0) AS has_codable_data
  FROM sig2
)
SELECT composite.*
FROM composite;
