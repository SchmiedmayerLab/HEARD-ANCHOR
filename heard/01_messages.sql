--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Messages: every patient medical advice request of a patient in the
-- analytic frame, in both directions, over the whole export. The export
-- stores message text in line fragments; they are joined back into one text
-- per message. Empty messages are dropped and exact duplicates (same patient,
-- time, direction and text) are reduced to one row.
-- Inputs:  ${SOURCE_DATASET}.messaging, ${WORK_DATASET}.cohort_analytic
-- Output:  ${WORK_DATASET}.messages

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.messages` AS
WITH collapsed AS (
  SELECT message_id, ANY_VALUE(parent_message_id) AS parent_message_id, pat_map_id,
    ANY_VALUE(pat_enc_csn_id) AS pat_enc_csn_id, created_time, to_or_from_pat,
    ANY_VALUE(subject) AS subject, ANY_VALUE(provider_name) AS provider_name,
    ANY_VALUE(routing_department_name) AS routing_department_name,
    STRING_AGG(msg_txt, '\n' ORDER BY line) AS msg_txt_full, COUNT(*) AS n_line_fragments
  FROM `${PROJECT_ID}.${SOURCE_DATASET}.messaging`
  WHERE message_type = 'Patient Medical Advice Request'
    AND pat_map_id IN (SELECT pat_map_id FROM `${PROJECT_ID}.${WORK_DATASET}.cohort_analytic`)
  GROUP BY message_id, pat_map_id, created_time, to_or_from_pat ),
nonempty AS (SELECT *, LENGTH(msg_txt_full) AS msg_length FROM collapsed
  WHERE msg_txt_full IS NOT NULL AND TRIM(msg_txt_full) != '' ),
dedup AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY pat_map_id, created_time, to_or_from_pat, msg_txt_full
      ORDER BY message_id) AS rn FROM nonempty )
SELECT message_id, parent_message_id, pat_map_id, pat_enc_csn_id, created_time, to_or_from_pat,
       subject, provider_name, routing_department_name, msg_txt_full, n_line_fragments, msg_length
FROM dedup WHERE rn = 1;
