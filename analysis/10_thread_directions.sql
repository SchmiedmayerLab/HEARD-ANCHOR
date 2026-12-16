--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Direction sequences of all threads. Each thread's messages in time order become a string of P
-- (from the patient) and A (to the patient), and the thread is classed as patient only, provider
-- only, question then answer, outreach then reaction, or two or more direction switches. Per class:
-- the threads, their share and the messages.
-- Inputs:  ${WORK_DATASET}.messages
-- Output:  one row per class

WITH msgs AS (
  SELECT message_id, parent_message_id, created_time, to_or_from_pat
  FROM `${PROJECT_ID}.${WORK_DATASET}.messages`
),
threads AS (
  SELECT COALESCE(parent_message_id, message_id) AS thread_root,
         COUNT(*) AS n_messages,
         STRING_AGG(CASE WHEN to_or_from_pat = 'From Patient' THEN 'P' ELSE 'A' END,
                    '' ORDER BY created_time, message_id) AS dir_seq
  FROM msgs
  WHERE to_or_from_pat IN ('From Patient', 'To Patient')
  GROUP BY 1
)
SELECT
  CASE
    WHEN REGEXP_CONTAINS(dir_seq, r'^P+$')   THEN 'patient only'
    WHEN REGEXP_CONTAINS(dir_seq, r'^A+$')   THEN 'provider only'
    WHEN REGEXP_CONTAINS(dir_seq, r'^P+A+$') THEN 'question then answer'
    WHEN REGEXP_CONTAINS(dir_seq, r'^A+P+$') THEN 'outreach then reaction'
    ELSE 'two or more direction switches'
  END AS pattern,
  COUNT(*) AS threads,
  ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct,
  SUM(n_messages) AS messages
FROM threads GROUP BY 1 ORDER BY threads DESC;
