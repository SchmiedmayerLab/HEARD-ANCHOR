--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- The shape of the included episodes: how many there are, the threads per episode, the median,
-- mean and 99th percentile of the span from first to last message in hours, and how many consist
-- of a single thread and of eleven or more threads. A second statement counts all episodes and
-- those whose calendar year carries no stage for the patient, which are not included. A third
-- counts the messages of the included episodes, by direction, and those of the episodes with at
-- least one patient message.
-- Inputs:  ${WORK_DATASET}.episodes_staged
-- Output:  one row per statement

SELECT COUNT(*) AS episodes,
  ROUND(AVG(n_threads), 2) AS threads_per_episode,
  ROUND(APPROX_QUANTILES(DATETIME_DIFF(episode_end, episode_start, MINUTE), 100)[OFFSET(50)]/60, 2) AS median_span_h,
  ROUND(AVG(DATETIME_DIFF(episode_end, episode_start, MINUTE))/60, 1) AS mean_span_h,
  ROUND(APPROX_QUANTILES(DATETIME_DIFF(episode_end, episode_start, MINUTE), 100)[OFFSET(99)]/60, 0) AS p99_span_h,
  COUNTIF(n_threads = 1) AS n_single,
  ROUND(100*COUNTIF(n_threads = 1)/COUNT(*), 1) AS pct_single,
  COUNTIF(n_threads >= 11) AS n_11plus,
  ROUND(100*COUNTIF(n_threads >= 11)/COUNT(*), 3) AS pct_11plus
FROM `${PROJECT_ID}.${WORK_DATASET}.episodes_staged`
WHERE episode_included = 1;

SELECT COUNT(*) AS episodes_all,
  COUNTIF(episode_included = 1) AS episodes_included,
  COUNTIF(episode_included = 0) AS episodes_not_included,
  ROUND(100*COUNTIF(episode_included = 0)/COUNT(*), 2) AS pct_not_included
FROM `${PROJECT_ID}.${WORK_DATASET}.episodes_staged`;

SELECT COUNT(*) AS episodes_included,
  SUM(n_messages) AS messages,
  SUM(n_patient_msgs) AS patient_messages,
  SUM(n_provider_msgs) AS provider_messages,
  COUNTIF(n_patient_msgs > 0) AS episodes_with_patient_message,
  SUM(IF(n_patient_msgs > 0, n_messages, 0)) AS messages_in_patient_episodes
FROM `${PROJECT_ID}.${WORK_DATASET}.episodes_staged`
WHERE episode_included = 1;
