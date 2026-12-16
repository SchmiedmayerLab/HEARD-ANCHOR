--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Patient messages by calendar year: their number, the median and 75th percentile of their length
-- in characters, how many receive a provider message within 30 days, and the median time to it.
-- Length is measured in characters on the raw text, before any stripping, since the stripped
-- version is a property of the extraction rather than of what the patient wrote. Years with fewer
-- than 500 patient messages are left out.
-- Inputs:  ${WORK_DATASET}.messages
-- Output:  one row per calendar year

WITH m AS (
  SELECT pat_map_id, message_id, parent_message_id, created_time, to_or_from_pat,
         msg_txt_full
  FROM `${PROJECT_ID}.${WORK_DATASET}.messages`
),
pat AS (
  SELECT message_id, pat_map_id, created_time, LENGTH(msg_txt_full) AS chars
  FROM m
  WHERE to_or_from_pat = 'From Patient' AND msg_txt_full IS NOT NULL
),
prov AS (
  SELECT pat_map_id, created_time FROM m WHERE to_or_from_pat != 'From Patient'
),
-- The first provider message that follows a patient message, for the same patient.
reply AS (
  SELECT p.message_id, MIN(r.created_time) AS answered
  FROM pat p
  JOIN prov r
    ON r.pat_map_id = p.pat_map_id
   AND r.created_time > p.created_time
   AND TIMESTAMP_DIFF(r.created_time, p.created_time, DAY) <= 30
  GROUP BY 1
)
SELECT
  EXTRACT(YEAR FROM p.created_time)                               AS yr,
  COUNT(*)                                                        AS patient_messages,
  -- 1000 buckets: message length has a heavy tail, so a coarse quantile would be imprecise.
  APPROX_QUANTILES(p.chars, 1000)[OFFSET(500)]                    AS median_chars,
  APPROX_QUANTILES(p.chars, 1000)[OFFSET(750)]                    AS chars_p75,
  COUNTIF(r.answered IS NOT NULL)                                 AS with_a_reply_in_30d,
  ROUND(APPROX_QUANTILES(
        IF(r.answered IS NOT NULL,
           TIMESTAMP_DIFF(r.answered, p.created_time, MINUTE) / 60.0, NULL),
        1000)[OFFSET(500)], 2)                                    AS median_latency_hours
FROM pat p
LEFT JOIN reply r USING (message_id)
GROUP BY yr
HAVING patient_messages >= 500
ORDER BY yr;

-- The thirty-day cap is a decision, not a detail. Without it a patient message never answered
-- would pair with the next provider message years later and the median would drift upward with
-- follow-up length rather than with responsiveness. with_a_reply_in_30d against patient_messages
-- is the share the cap excludes and has to be read beside the latency, since a falling latency
-- with a falling reply share is not an improvement.
--
-- This is message-level and thread-agnostic: any later provider message to the same patient
-- counts, not only one in the same thread, since a reply under a new subject line is still a
-- reply; the latency is therefore a lower bound on the time to a topically matched answer.
