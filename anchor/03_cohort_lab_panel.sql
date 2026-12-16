--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Laboratory panel: every laboratory result of a cohort patient that maps to
-- one of the CKM analytes, labelled with a ckm_lab code. Analytes are matched
-- by LOINC code, with name-based fallbacks for results without a LOINC code.
-- Inputs:  ${SOURCE_DATASET}.lab_result, ${WORK_DATASET}.cohort_base
-- Output:  ${WORK_DATASET}.cohort_lab_panel

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_lab_panel` AS
SELECT * FROM (
  SELECT l.pat_map_id, l.loinc_code, l.base_name, l.lab_name, l.ord_num_value,
    l.ord_value, l.reference_unit, l.result_flag, l.result_time,
    CASE
      WHEN ( l.loinc_code IN ('4548-4','17856-6','17855-8','4549-2','4547-6','41995-2')
             OR ((l.loinc_code IS NULL OR l.loinc_code='NOLOINC') AND UPPER(l.base_name) IN ('A1C','HBA1C')) )
           AND COALESCE(UPPER(l.base_name),'') <> 'EMGL' THEN 'hba1c'
      WHEN l.loinc_code IN ('33914-3','48642-3','48643-1','50044-7','50210-4','62238-1','88293-6','88294-4','98979-8','98980-6','98981-4','77147-7','69405-9')
        OR ((l.loinc_code IS NULL OR l.loinc_code='NOLOINC') AND UPPER(l.base_name) IN ('EGFR','GFR','EGFRAA','EGFRCYSTATC','12789R','GEGFR')
             AND NOT REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'mutation')) THEN 'egfr'
      WHEN l.loinc_code IN ('2160-0','38483-4','14682-9')
        OR REGEXP_CONTAINS(LOWER(COALESCE(l.base_name,l.lab_name,'')), r'^creatinine,? *serum|^creatinine$|^creat,? serum|^creat$') THEN 'creatinine_serum'
      WHEN l.loinc_code IN ('9318-7','14959-1','30000-4','32294-1','77253-3','13705-9','14585-4')
        OR ((l.loinc_code IS NULL OR l.loinc_code='NOLOINC') AND UPPER(l.base_name)='UALBCR') THEN 'uacr'
      WHEN l.loinc_code IN ('14957-5','14958-3','30003-8','1754-1','14956-7')
        OR REGEXP_CONTAINS(LOWER(COALESCE(l.base_name,l.lab_name,'')), r'^microalbumin,? *(urine|24)|^microalb$') THEN 'urine_microalbumin'
      WHEN l.loinc_code IN ('2093-3','14647-2','9830-1')
        OR REGEXP_CONTAINS(LOWER(COALESCE(l.base_name,l.lab_name,'')), r'^cholesterol,? *total|^total cholesterol|^chol,? *total|^chol$') THEN 'tc'
      WHEN l.loinc_code = '2085-9'
        OR ((l.loinc_code IS NULL OR l.loinc_code='NOLOINC') AND UPPER(l.base_name) IN ('HDL','HDLCHOL')
             AND NOT REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'non')) THEN 'hdl'
      WHEN l.loinc_code IN ('2089-1','13457-7','18262-6','39469-2','55440-2')
        OR REGEXP_CONTAINS(LOWER(COALESCE(l.base_name,l.lab_name,'')), r'\bldl\b|ldl-c|ldl cholesterol') THEN 'ldl'
      WHEN ( l.loinc_code IN ('14927-8','2571-8')
             OR ((l.loinc_code IS NULL OR l.loinc_code='NOLOINC') AND UPPER(l.base_name) IN ('TGL','TRIG')) )
           AND NOT REGEXP_CONTAINS(LOWER(COALESCE(l.lab_name,'')), r'fluid') THEN 'triglycerides'
      WHEN l.loinc_code = '1558-6' OR UPPER(l.base_name)='GLUF' THEN 'glucose'
      WHEN l.loinc_code IN ('1518-0','1514-9','14771-0','20436-2','12610-2','1521-4')
        OR UPPER(l.base_name) IN ('GLT2','GTT2','GTTPP2') THEN 'ogtt_2h'
      WHEN l.loinc_code IN ('1742-6','1743-4')
        OR REGEXP_CONTAINS(LOWER(COALESCE(l.base_name,l.lab_name,'')), r'^alt$|alanine aminotransferase|sgpt') THEN 'alt'
      WHEN l.loinc_code IN ('1920-8','1916-6')
        OR REGEXP_CONTAINS(LOWER(COALESCE(l.base_name,l.lab_name,'')), r'^ast$|aspartate aminotransferase|sgot') THEN 'ast'
      WHEN l.loinc_code IN ('1751-7','61151-7')
        OR REGEXP_CONTAINS(LOWER(COALESCE(l.base_name,l.lab_name,'')), r'^albumin,? *serum|^alb,? *serum') THEN 'serum_albumin'
      ELSE NULL
    END AS ckm_lab
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.lab_result` l
  INNER JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_base` c ON l.pat_map_id = c.pat_map_id
  WHERE l.result_time IS NOT NULL )
WHERE ckm_lab IS NOT NULL;
