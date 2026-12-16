--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Year staging: one CKM stage per patient and calendar year, the stage time
-- series. Joins the annual staging inputs (coronary calcium, ankle-brachial
-- index, cardiac biomarkers, predicted risk) to the year criteria without
-- dropping any patient-year; a missing input counts as absent. Precedence as
-- in the patient-level staging: Stage 4, Stage 3, UNCODABLE, Stage 2,
-- Stage 1, Stage 0. A patient-year that qualifies for Stage 3 only through an
-- annual input is Stage 3, not UNCODABLE. Stage 4 is split into 4a and 4b.
-- Inputs:  ${WORK_DATASET}.cohort_ckm_year_criteria, cohort_cac_by_year,
--          cohort_abi_by_year, cohort_prehf_by_year,
--          cohort_prevent_result_by_year
-- Output:  ${WORK_DATASET}.cohort_ckm_staged_by_year

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged_by_year` AS
SELECT b.*,
  COALESCE(cac.cac_ge100_year,0) AS cac_ge100, COALESCE(abi.abi_low_year,0) AS abi_low,
  COALESCE(ph.prehf_pos_year,0) AS prehf_pos,
  COALESCE(pv.prevent_ge20,0) AS prevent_ge20, pv.prevent_cvd_10y,
  CASE WHEN b.clinical_cvd=1 THEN 'Stage_4'
       WHEN (b.ckd_very_high=1 OR b.kidney_failure=1 OR COALESCE(ph.prehf_pos_year,0)=1
             OR COALESCE(pv.prevent_ge20,0)=1 OR COALESCE(cac.cac_ge100_year,0)=1
             OR COALESCE(abi.abi_low_year,0)=1) THEN 'Stage_3'
       WHEN b.has_codable_data=0 THEN 'UNCODABLE'
       WHEN b.s2_any=1 THEN 'Stage_2' WHEN b.s1_any=1 THEN 'Stage_1' ELSE 'Stage_0' END AS ckm_stage,
  CASE WHEN b.clinical_cvd=1 AND b.kidney_failure=1 THEN 'Stage_4b'
       WHEN b.clinical_cvd=1 THEN 'Stage_4a' ELSE NULL END AS stage_4ab
FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_year_criteria` b
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_cac_by_year`            cac USING (pat_map_id, anchor_year)
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_abi_by_year`            abi USING (pat_map_id, anchor_year)
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_prehf_by_year`          ph  USING (pat_map_id, anchor_year)
LEFT JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_prevent_result_by_year` pv  USING (pat_map_id, anchor_year);
