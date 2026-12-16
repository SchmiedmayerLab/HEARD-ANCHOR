--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Clean messages: the messages table with the message text converted from
-- rich text format to plain text. The cascade removes the wrapper and the
-- formatting groups (font, colour, style and list tables), maps the common
-- escaped accents and symbols, turns paragraph and line controls into line
-- breaks, drops the remaining control words and braces, and normalises
-- whitespace. Embedded
-- image data, which appears as runs of 200 or more hexadecimal characters,
-- is removed last. All other columns are carried over; the message length
-- is recomputed on the clean text.
-- Inputs:  ${WORK_DATASET}.messages
-- Output:  ${WORK_DATASET}.messages_clean

CREATE OR REPLACE TABLE
  `${PROJECT_ID}.${WORK_DATASET}.messages_clean` AS
WITH c AS (
  SELECT
    m.message_id, m.parent_message_id, m.pat_map_id, m.pat_enc_csn_id,
    m.created_time, m.to_or_from_pat, m.subject, m.provider_name,
    m.routing_department_name,
    REGEXP_REPLACE(TRIM(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(IF(REGEXP_CONTAINS(m.msg_txt_full,
      r"^\s*\{\s*\\rtf1"), REGEXP_REPLACE(m.msg_txt_full,
      r"[\r\n]+", ""), m.msg_txt_full),
      r"(?i)\\'92", "'"),
      r"(?i)\\'93", '"'),
      r"(?i)\\'94", '"'),
      r"(?i)\\'e9", "é"),
      r"(?i)\\'e8", "è"),
      r"(?i)\\'e1", "á"),
      r"(?i)\\'ed", "í"),
      r"(?i)\\'f3", "ó"),
      r"(?i)\\'fa", "ú"),
      r"(?i)\\'f1", "ñ"),
      r"(?i)\\'fc", "ü"),
      r"(?i)\\'d1", "Ñ"),
      r"(?i)\\'b7", "·"),
      r"(?i)\\'95", "•"),
      r"(?i)\\'85", "…"),
      r"(?i)\\'a7", "§"),
      r"(?i)\\'a0", " "),
      r"(?i)\\'ae", "®"),
      r"(?i)\\'bd", "½"),
      r"(?i)\\'97", "—"),
      r"(?i)\\'96", "–"),
      r"(?i)\\'a9", "©"),
      r"(?i)\\'b0", "°"),
      r"(?i)\\'99", "™"),
      r"(?i)\\'[0-9a-f]{2}", " "),
      r"\{\\\*?(fonttbl|colortbl|stylesheet|listtable|listoverridetable|generator|info|\*)[^{}]*(\{[^{}]*(\{[^{}]*(\{[^{}]*(\{[^{}]*(\{[^{}]*\}[^{}]*)*\}[^{}]*)*\}[^{}]*)*\}[^{}]*)*\}[^{}]*)*\}", " "),
      r"\{\\\*?(fonttbl|colortbl|stylesheet|listtable|listoverridetable|generator|info|\*)[^{}]*(\{[^{}]*(\{[^{}]*(\{[^{}]*(\{[^{}]*(\{[^{}]*\}[^{}]*)*\}[^{}]*)*\}[^{}]*)*\}[^{}]*)*\}[^{}]*)*\}", " "),
      r"\{\\\*[^{}]*(\{[^{}]*(\{[^{}]*(\{[^{}]*\}[^{}]*)*\}[^{}]*)*\}[^{}]*)*\}", " "),
      r"^\s*\{\s*\\rtf1", ''),
      r"\\par[d]?\b|\\line\b", '\n'),
      r"\\[a-zA-Z]+-?\d* ?", " "),
      r"\\~", " "),
      r"\\+", " "),
      r"[{}]", " "),
      r"[ \t]+", " "),
      r" *\n *", '\n'),
      r"\n{3,}", '\n\n'),
      r"^\s+", ''),
      r"\s+$", '')),
      r"[0-9A-Fa-f]{200,}", "") AS msg_txt_full,
    m.n_line_fragments
  FROM `${PROJECT_ID}.${WORK_DATASET}.messages` m
)
SELECT c.*, LENGTH(c.msg_txt_full) AS msg_length
FROM c;
