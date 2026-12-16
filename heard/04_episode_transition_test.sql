--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Subject-line test of the episode assignment. For each thread within a
-- provisional episode, the subject of its first message is compared with the
-- subject of the previous thread: a reply prefix (Re:) verifies the
-- continuation, a different subject stem contradicts it, an equal stem
-- without reply prefix leaves it uncertain. The first thread of an episode
-- is the episode start. A second statement counts the transitions per class
-- with their share of all transitions that are not an episode start.
-- Inputs:  ${WORK_DATASET}.messages, ${WORK_DATASET}.episode_thread_map
-- Output:  ${WORK_DATASET}.episode_transition_test, then one row per class

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.episode_transition_test` AS
WITH thread_subj AS (
  SELECT COALESCE(parent_message_id, message_id) AS thread_root,
         ARRAY_AGG(subject ORDER BY created_time ASC LIMIT 1)[OFFSET(0)] AS thread_subject
  FROM `${PROJECT_ID}.${WORK_DATASET}.messages`
  GROUP BY thread_root
),
thread_subj_class AS (
  SELECT thread_root, thread_subject,
    REGEXP_CONTAINS(IFNULL(thread_subject, ''), r'(?i)^\s*re:') AS has_re_prefix,
    TRIM(REGEXP_REPLACE(IFNULL(thread_subject, ''), r'(?i)^(\s*re:\s*)+', '')) AS subject_stem
  FROM thread_subj
),
episode_ordered AS (
  SELECT m.episode_id, m.pat_map_id, m.thread_root, m.thread_start, m.episode_seq,
         LAG(m.thread_root) OVER w AS prev_thread_root,
         ROW_NUMBER() OVER w AS thread_pos_in_episode
  FROM `${PROJECT_ID}.${WORK_DATASET}.episode_thread_map` m
  WINDOW w AS (PARTITION BY m.episode_id ORDER BY m.thread_start)
)
SELECT eo.episode_id, eo.pat_map_id, eo.thread_root, eo.prev_thread_root, eo.thread_pos_in_episode,
  cur.thread_subject AS cur_subject, prev.thread_subject AS prev_subject,
  cur.has_re_prefix AS cur_has_re, cur.subject_stem AS cur_stem, prev.subject_stem AS prev_stem,
  CASE
    WHEN eo.prev_thread_root IS NULL THEN 'episode_start'
    WHEN cur.has_re_prefix THEN 'verified'
    WHEN cur.subject_stem != prev.subject_stem THEN 'contradicted'
    ELSE 'uncertain'
  END AS transition_class
FROM episode_ordered eo
JOIN thread_subj_class cur       ON cur.thread_root  = eo.thread_root
LEFT JOIN thread_subj_class prev ON prev.thread_root = eo.prev_thread_root;

SELECT transition_class, COUNT(*) AS transitions,
  ROUND(100*COUNT(*)/SUM(COUNT(*)) OVER (), 1) AS pct
FROM `${PROJECT_ID}.${WORK_DATASET}.episode_transition_test`
WHERE transition_class != 'episode_start'
GROUP BY transition_class
ORDER BY transitions DESC;
