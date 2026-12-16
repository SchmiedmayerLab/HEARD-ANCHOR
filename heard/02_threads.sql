--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Threads: messages grouped by the reply chain of the export, using the
-- parent message as the thread root. Per thread: message count, start and
-- end time, counts per direction, the direction sequence (P for patient, A
-- for the care team), the first and last direction, and the ordered message
-- identifiers.
-- Inputs:  ${WORK_DATASET}.messages
-- Output:  ${WORK_DATASET}.threads

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.threads` AS
SELECT
  pat_map_id,
  COALESCE(parent_message_id, message_id) AS thread_root,
  COUNT(DISTINCT message_id) AS n_messages,
  MIN(created_time) AS thread_start,
  MAX(created_time) AS thread_end,
  COUNTIF(to_or_from_pat = 'From Patient') AS n_patient_msgs,
  COUNTIF(to_or_from_pat = 'To Patient')   AS n_provider_msgs,
  STRING_AGG(CASE WHEN to_or_from_pat = 'From Patient' THEN 'P' ELSE 'A' END, '' ORDER BY created_time) AS direction_sequence,
  ARRAY_AGG(to_or_from_pat ORDER BY created_time ASC  LIMIT 1)[OFFSET(0)] AS first_dir,
  ARRAY_AGG(to_or_from_pat ORDER BY created_time DESC LIMIT 1)[OFFSET(0)] AS last_dir,
  ARRAY_AGG(message_id ORDER BY created_time ASC) AS message_ids
FROM `${PROJECT_ID}.${WORK_DATASET}.messages`
GROUP BY pat_map_id, thread_root;
