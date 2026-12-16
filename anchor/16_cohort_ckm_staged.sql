--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Staging: one CKM stage per patient, from the criteria table evaluated at
-- the index date and the per-patient staging inputs, which summarise the
-- whole record. The staging inputs are joined without ever dropping a
-- patient; a missing input counts as absent. Stage 2 is decided
-- from the criteria plus the triglyceride threshold and the KDIGO risk grid
-- built here from eGFR and UACR; Stage 3 from very-high-risk kidney disease,
-- kidney failure, pre-heart-failure biomarkers, predicted risk, coronary
-- calcium or the ankle-brachial index; Stage 4 from clinical cardiovascular
-- disease. The order of the CASE is the precedence: Stage 4, Stage 3,
-- UNCODABLE, Stage 2, Stage 1, Stage 0. The output keeps every criterion and
-- input flag.
-- Inputs:  ${WORK_DATASET}.cohort_ckm_criteria, cohort_dx_lifetime,
--          cohort_prehf_biomarker, cohort_prevent_result, cohort_cac,
--          cohort_abi
-- Output:  ${WORK_DATASET}.cohort_ckm_staged

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged` AS
WITH r AS (
  SELECT cr.*,
    COALESCE(x.dx_cvd_atrial_fibrillation, 0)                                             AS dx_cvd_atrial_fibrillation,
    COALESCE(x.dx_ckd_kidney_failure, 0)                                                  AS dx_ckd_kidney_failure,
    GREATEST(COALESCE(ph.prehf_ntprobnp_pos,0), COALESCE(ph.prehf_hstnt_pos,0),
             COALESCE(ph.prehf_hstni_pos,0))                                              AS prehf_pos,
    COALESCE(pv.prevent_ge20, 0)                                                          AS prevent_ge20,
    COALESCE(cac.cac_ge100, 0)                                                            AS cac_ge100,
    COALESCE(abi.abi_low, 0)                                                              AS abi_low,
    IF(most_recent_tg >= 150 OR dx_hypertg = 1, 1, 0)                                     AS s2_hypertg,
    IF( (min_egfr_in_window BETWEEN 45 AND 59 AND max_uacr_in_window >= 300)
     OR (min_egfr_in_window BETWEEN 30 AND 44 AND max_uacr_in_window >= 30)
     OR (min_egfr_in_window < 30) OR dx_ckd_g4 = 1, 1, 0)                                 AS ckd_very_high,
    IF( (min_egfr_in_window >= 60 AND max_uacr_in_window >= 30)
     OR (min_egfr_in_window BETWEEN 45 AND 59 AND (max_uacr_in_window < 300 OR max_uacr_in_window IS NULL))
     OR (min_egfr_in_window BETWEEN 30 AND 44 AND (max_uacr_in_window <  30 OR max_uacr_in_window IS NULL))
     OR dx_ckd_moderate = 1, 1, 0)                                                        AS ckd_moderate_high,
    IF(min_egfr_in_window < 15 OR dx_ckd_dialysis = 1 OR dx_ckd_transplant = 1
       OR COALESCE(x.dx_ckd_kidney_failure,0) = 1, 1, 0)                                  AS kidney_failure,
    IF(dx_cvd_ihd=1 OR dx_cvd_heart_failure=1 OR dx_cvd_stroke=1 OR dx_cvd_pad=1
       OR dx_cvd_revascularization=1 OR COALESCE(x.dx_cvd_atrial_fibrillation,0)=1, 1, 0) AS clinical_cvd
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_criteria` cr
  LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_dx_lifetime`     x   USING (pat_map_id)
  LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_prehf_biomarker` ph  USING (pat_map_id)
  LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_prevent_result`  pv  USING (pat_map_id)
  LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_cac`             cac USING (pat_map_id)
  LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_abi`             abi USING (pat_map_id)
)
SELECT *,
  CASE
    WHEN clinical_cvd = 1                                                               THEN 'Stage_4'
    WHEN (ckd_very_high=1 OR kidney_failure=1 OR prehf_pos=1
          OR prevent_ge20=1 OR cac_ge100=1 OR abi_low=1)                               THEN 'Stage_3'
    WHEN has_codable_data = 0                                                           THEN 'UNCODABLE'
    WHEN GREATEST(s2_htn, s2_t2d, s2_hypertg, ckd_moderate_high,
                  s2_metabolic_syndrome) = 1                                            THEN 'Stage_2'
    WHEN s1_any = 1                                                                     THEN 'Stage_1'
    ELSE 'Stage_0'
  END AS ckm_stage
FROM r;
