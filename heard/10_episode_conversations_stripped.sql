--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Stripped conversations: the transcripts with quoted message history
-- removed. Each transcript is split into its turns, every turn is cut at
-- the first quoted-history marker and trimmed, turns that become empty are
-- dropped, and the remaining turns are rejoined in their original order.
-- Inputs:  ${WORK_DATASET}.episode_conversations
-- Output:  ${WORK_DATASET}.episode_conversations_stripped

CREATE OR REPLACE TABLE
  `${PROJECT_ID}.${WORK_DATASET}.episode_conversations_stripped` AS
SELECT
  final_episode_id, pat_map_id, n_messages, n_patient_msgs, n_provider_msgs,
  conv_start, conv_end, first_subject,
  (SELECT STRING_AGG(stripped, '\n\n---\n\n' ORDER BY off)
   FROM (
     SELECT off, RTRIM(REGEXP_REPLACE(turn, r"(?is)-{2,}\s*Message\s*-{2,}.*$", '')) AS stripped
     FROM UNNEST(SPLIT(conversation_text, '\n\n---\n\n')) AS turn WITH OFFSET off
   )
   WHERE TRIM(stripped) != ''
  ) AS conversation_text
FROM `${PROJECT_ID}.${WORK_DATASET}.episode_conversations`;
