--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Episode conversations: one transcript per included episode, built from
-- the clean messages of its threads. Each message becomes one turn with a
-- speaker and date header, turns are joined in time order with a separator
-- line, and message and transcript length are capped. Also carries the
-- message counts, the time span and the subject of the first message.
-- Inputs:  ${WORK_DATASET}.episodes, episodes_staged, messages_clean
-- Output:  ${WORK_DATASET}.episode_conversations

CREATE OR REPLACE TABLE
  `${PROJECT_ID}.${WORK_DATASET}.episode_conversations` AS
WITH episode_threads AS (
  SELECT DISTINCT e.final_episode_id, e.thread_root
  FROM `${PROJECT_ID}.${WORK_DATASET}.episodes` e
  JOIN `${PROJECT_ID}.${WORK_DATASET}.episodes_staged` s
    USING (final_episode_id)
  WHERE s.episode_included = 1
),
episode_messages AS (
  SELECT
    et.final_episode_id,
    m.pat_map_id,
    m.message_id,
    m.created_time,
    m.subject,
    SUBSTR(m.msg_txt_full, 1, 500000) AS msg_txt_full,
    IF(m.to_or_from_pat = 'From Patient', 1, 0) AS is_patient_msg
  FROM episode_threads et
  JOIN `${PROJECT_ID}.${WORK_DATASET}.messages_clean` m
    ON COALESCE(m.parent_message_id, m.message_id) = et.thread_root
),
assembled AS (
  SELECT
    final_episode_id,
    ANY_VALUE(pat_map_id)                          AS pat_map_id,
    COUNT(*)                                       AS n_messages,
    SUM(is_patient_msg)                            AS n_patient_msgs,
    COUNT(*) - SUM(is_patient_msg)                 AS n_provider_msgs,
    MIN(created_time)                              AS conv_start,
    MAX(created_time)                              AS conv_end,
    ARRAY_AGG(subject ORDER BY created_time, message_id LIMIT 1)[OFFSET(0)] AS first_subject,
    STRING_AGG(
      FORMAT('[%s | %s]\n%s',
             IF(is_patient_msg = 1, 'PATIENT', 'PROVIDER'),
             FORMAT_DATE('%Y-%m-%d', DATE(created_time)),
             msg_txt_full),
      '\n\n---\n\n'
      ORDER BY created_time, message_id
    )                                              AS conversation_text
  FROM episode_messages
  GROUP BY final_episode_id
)
SELECT
  final_episode_id, pat_map_id, n_messages, n_patient_msgs, n_provider_msgs,
  conv_start, conv_end, first_subject,
  SUBSTR(conversation_text, 1, 900000) AS conversation_text
FROM assembled;
