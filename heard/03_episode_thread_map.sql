--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Episode assignment of threads by timing. Threads of a patient are ordered
-- by start time; a thread continues the previous episode when it follows
-- within 15 minutes in the same direction, or when the direction switches
-- within 7 days (168 hours). Otherwise it starts a new episode. Each thread
-- receives a provisional episode identifier; the subject-line test in the
-- next step refines this assignment.
-- Inputs:  ${WORK_DATASET}.threads
-- Output:  ${WORK_DATASET}.episode_thread_map

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.episode_thread_map` AS
WITH ordered AS (
  SELECT pat_map_id, thread_root, thread_start, thread_end, first_dir, last_dir,
         direction_sequence, n_messages, n_patient_msgs, n_provider_msgs,
         LAG(thread_end) OVER w AS prev_thread_end,
         LAG(last_dir)   OVER w AS prev_last_dir
  FROM `${PROJECT_ID}.${WORK_DATASET}.threads`
  WINDOW w AS (PARTITION BY pat_map_id ORDER BY thread_start)
),
flagged AS (
  SELECT *,
    CASE
      WHEN prev_thread_end IS NULL THEN 1
      WHEN prev_last_dir = first_dir
           AND TIMESTAMP_DIFF(thread_start, prev_thread_end, MINUTE) <= 15 THEN 0
      WHEN prev_last_dir = first_dir THEN 1
      WHEN TIMESTAMP_DIFF(thread_start, prev_thread_end, HOUR) > 168 THEN 1
      ELSE 0
    END AS is_new_episode
  FROM ordered
),
with_episode AS (
  SELECT *,
    SUM(is_new_episode) OVER (PARTITION BY pat_map_id ORDER BY thread_start
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS episode_seq
  FROM flagged
)
SELECT pat_map_id,
  CONCAT(pat_map_id, '_ep', CAST(episode_seq AS STRING)) AS episode_id,
  episode_seq, thread_root, thread_start, thread_end, first_dir, last_dir,
  direction_sequence, n_messages, n_patient_msgs, n_provider_msgs
FROM with_episode;
