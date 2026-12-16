--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- The stage mix per calendar year, with a patient denominator: one row per patient per year, so
-- counting rows counts patients. Step 0 verifies that the year layer holds one stage per
-- patient-year, because every share below rests on it. Step 1 is the series over the whole
-- cohort: patients, staged patients, the uncodable share, and the five stage shares of the
-- staged patients, which sum to 100. Step 2 restricts the series to the patients who sent a
-- message that year, the messaging cohort, with all five stages; a stacked panel needs all five,
-- and the uncodable share is carried so that a drift cannot pass unseen.
-- Inputs:  ${WORK_DATASET}.cohort_ckm_staged_by_year, ${WORK_DATASET}.episode_conversations
-- Output:  three result sets, one row per year

-- STEP 0: one stage per patient-year? rows must equal patient-years.
SELECT COUNT(*) AS rows_, COUNT(DISTINCT FORMAT('%s|%d', pat_map_id, anchor_year)) AS pat_years
FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged_by_year`
WHERE anchor_year BETWEEN ${YEAR_START} AND ${YEAR_END};

-- STEP 1: the series over the whole cohort, one row per year.
WITH py AS (
  SELECT anchor_year, pat_map_id, ckm_stage
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged_by_year`
  WHERE anchor_year BETWEEN ${YEAR_START} AND ${YEAR_END}
)
SELECT
  anchor_year                                                    AS yr,
  COUNT(*)                                                       AS patients_all,
  COUNTIF(ckm_stage != 'UNCODABLE')                              AS patients_staged,
  ROUND(100 * COUNTIF(ckm_stage = 'UNCODABLE') / COUNT(*), 2)    AS pct_uncodable,
  -- of staged patients: these five sum to 100
  ROUND(100 * COUNTIF(ckm_stage = 'Stage_0')
        / NULLIF(COUNTIF(ckm_stage != 'UNCODABLE'), 0), 2)       AS pct_stage0,
  ROUND(100 * COUNTIF(ckm_stage = 'Stage_1')
        / NULLIF(COUNTIF(ckm_stage != 'UNCODABLE'), 0), 2)       AS pct_stage1,
  ROUND(100 * COUNTIF(ckm_stage = 'Stage_2')
        / NULLIF(COUNTIF(ckm_stage != 'UNCODABLE'), 0), 2)       AS pct_stage2,
  ROUND(100 * COUNTIF(ckm_stage = 'Stage_3')
        / NULLIF(COUNTIF(ckm_stage != 'UNCODABLE'), 0), 2)       AS pct_stage3,
  ROUND(100 * COUNTIF(ckm_stage = 'Stage_4')
        / NULLIF(COUNTIF(ckm_stage != 'UNCODABLE'), 0), 2)       AS pct_stage4
FROM py
GROUP BY yr
ORDER BY yr;

-- STEP 2: the same series restricted to the patients who sent a message that year, with all
-- five stages. The five shares must sum to 100.00 in every row.
WITH py AS (
  SELECT anchor_year, pat_map_id, ckm_stage
  FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_ckm_staged_by_year`
  WHERE anchor_year BETWEEN ${YEAR_START} AND ${YEAR_END}
),
msg AS (
  SELECT DISTINCT pat_map_id, EXTRACT(YEAR FROM conv_start) AS yr
  FROM `${PROJECT_ID}.${WORK_DATASET}.episode_conversations`
)
SELECT
  p.anchor_year                                                     AS yr,
  COUNT(*)                                                          AS messaging_patients,
  COUNTIF(p.ckm_stage != 'UNCODABLE')                               AS patients_staged,
  ROUND(100 * COUNTIF(p.ckm_stage = 'Stage_0')
        / NULLIF(COUNTIF(p.ckm_stage != 'UNCODABLE'), 0), 2)        AS pct_stage0,
  ROUND(100 * COUNTIF(p.ckm_stage = 'Stage_1')
        / NULLIF(COUNTIF(p.ckm_stage != 'UNCODABLE'), 0), 2)        AS pct_stage1,
  ROUND(100 * COUNTIF(p.ckm_stage = 'Stage_2')
        / NULLIF(COUNTIF(p.ckm_stage != 'UNCODABLE'), 0), 2)        AS pct_stage2,
  ROUND(100 * COUNTIF(p.ckm_stage = 'Stage_3')
        / NULLIF(COUNTIF(p.ckm_stage != 'UNCODABLE'), 0), 2)        AS pct_stage3,
  ROUND(100 * COUNTIF(p.ckm_stage = 'Stage_4')
        / NULLIF(COUNTIF(p.ckm_stage != 'UNCODABLE'), 0), 2)        AS pct_stage4,
  ROUND(100 * COUNTIF(p.ckm_stage = 'UNCODABLE') / COUNT(*), 2)     AS pct_uncodable
FROM py p
JOIN msg m ON m.pat_map_id = p.pat_map_id AND m.yr = p.anchor_year
GROUP BY yr
ORDER BY yr;
