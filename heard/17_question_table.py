#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Question table with the normalized join key.

Reads the question table written by 12_merge_extractions.py, drops the questions of episodes on
the leak exclusion list and adds q_norm, the normalized question text that joins every question
to its row in the unique question list and so to its embedding and cluster label. The nine
question columns are passed through unchanged.

Rows without a canonical question are kept here, although the unique question list leaves them
out. The normalization is the same expression as in 16_unique_questions.py and must not change.

Inputs:
  --by-question  the question table written by 12_merge_extractions.py (its --by-question)
  --leak-list    the list written by 15_leak_exclusion_list.py (its --out)
Output:
  --out          parquet with final_episode_id, pat_map_id, both_direction, parse_mode,
                 canonical_question, mentioned_specifics, question_type, provider_answer,
                 answer_status and q_norm
"""
import argparse
import time
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(description="Question table with the normalized join key.")
parser.add_argument("--by-question", required=True,
                    help="question table written by 12_merge_extractions.py")
parser.add_argument("--leak-list", required=True,
                    help="leak exclusion list written by 15_leak_exclusion_list.py")
parser.add_argument("--out", required=True, help="output parquet")
args = parser.parse_args()

QUESTIONS = args.by_question
LEAK = args.leak_list
OUT = args.out
BATCH = 500_000

COLS = ["final_episode_id", "pat_map_id", "both_direction", "parse_mode",
        "canonical_question", "mentioned_specifics", "question_type",
        "provider_answer", "answer_status"]


def q_norm_of(s: pd.Series) -> pd.Series:
    """Exact normalization, shared by every step that matches questions; do not change."""
    return s.astype(str).str.strip().str.lower().str.replace(r"\s+", " ", regex=True)


print("=" * 78)
print("question table with the normalized join key")
print("=" * 78)
t0 = time.time()

leak = pq.read_table(LEAK, columns=["final_episode_id"]).column(0).to_pandas()
leak_h = np.unique(pd.util.hash_pandas_object(leak, index=False).to_numpy(np.uint64))
print(f"leak-exclusion ids: {len(leak):,}")

writer = None
count = 0
n_leak_dropped = 0
pf = pq.ParquetFile(QUESTIONS)
scanned = 0
for b in pf.iter_batches(columns=COLS, batch_size=BATCH):
    t = pa.Table.from_batches([b])
    scanned += t.num_rows
    ids = t.column("final_episode_id").to_pandas()
    h = pd.util.hash_pandas_object(ids, index=False).to_numpy(np.uint64)
    n_pre = t.num_rows
    t = t.filter(pa.array(~np.isin(h, leak_h)))
    n_leak_dropped += n_pre - t.num_rows
    if t.num_rows == 0:
        continue
    qn = q_norm_of(t.column("canonical_question").to_pandas())
    t = t.append_column("q_norm", pa.array(qn.values, type=pa.large_string()))
    if writer is None:
        writer = pq.ParquetWriter(OUT, t.schema)
    writer.write_table(t)
    count += t.num_rows
    print(f"  scanned {scanned:,} | written {count:,} | "
          f"{time.time()-t0:.0f}s", flush=True)
if writer:
    writer.close()

print("\n--- RESULT ---")
print(f"  rows in leak-excluded episodes dropped: {n_leak_dropped:,}")
print(f"  questions written : {count:,}")
print(f"  wrote {OUT}")
print(f"  wall time {time.time()-t0:.0f}s")
print("\n  -> cluster labels are joined onto this table via q_norm.")
print("=" * 78)
