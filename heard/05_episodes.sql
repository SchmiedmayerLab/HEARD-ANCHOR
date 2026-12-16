--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Final episodes: the provisional episode assignment refined by the
-- subject-line test. A thread opens a new episode when it is an episode
-- start or when its subject contradicts the previous thread; verified and
-- uncertain transitions continue the episode. One row per thread with its
-- final episode identifier; episodes are counted as distinct identifiers.
-- Inputs:  ${WORK_DATASET}.episode_thread_map, ${WORK_DATASET}.episode_transition_test
-- Output:  ${WORK_DATASET}.episodes

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.episodes` AS
WITH joined AS (
  SELECT m.pat_map_id, m.thread_root, m.thread_start, m.thread_end, m.first_dir, m.last_dir,
         m.direction_sequence, m.n_messages, m.n_patient_msgs, m.n_provider_msgs,
         m.episode_id AS step1_episode_id, t.transition_class
  FROM `${PROJECT_ID}.${WORK_DATASET}.episode_thread_map` m
  JOIN `${PROJECT_ID}.${WORK_DATASET}.episode_transition_test` t
    ON t.thread_root = m.thread_root
),
flagged AS (
  SELECT *,
    CASE WHEN transition_class IN ('episode_start','contradicted') THEN 1 ELSE 0 END AS is_new_final_episode
  FROM joined
),
with_final AS (
  SELECT *,
    SUM(is_new_final_episode) OVER (PARTITION BY pat_map_id ORDER BY thread_start
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS final_episode_seq
  FROM flagged
)
SELECT pat_map_id,
  CONCAT(pat_map_id, '_fep', CAST(final_episode_seq AS STRING)) AS final_episode_id,
  step1_episode_id, final_episode_seq, thread_root, thread_start, thread_end,
  first_dir, last_dir, direction_sequence, transition_class,
  n_messages, n_patient_msgs, n_provider_msgs
FROM with_final;
