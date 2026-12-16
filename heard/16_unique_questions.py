#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Unique normalized questions of the extraction output.

Reads the question table written by 12_merge_extractions.py and writes every distinct
normalized question text once, in the order of its first occurrence. The row order of the
output is the row order of the embedding matrix built from it.

Rows are dropped in this order: questions of episodes on the leak exclusion list, questions
without a canonical question, and questions whose text is empty after normalization. The
normalization strips the text, lower-cases it and collapses runs of whitespace; every step that
matches questions to this list uses the same expression, so it must not change.

The deduplication runs in two passes: the normalized texts are streamed to a temporary
single-column file while their hashes are collected, one global sort of the hashes marks the
first occurrence of every text, and a second pass copies those rows out of the temporary file.

Inputs:
  --by-question  the question table written by 12_merge_extractions.py (its --by-question)
  --leak-list    the list written by 15_leak_exclusion_list.py (its --out)
Output:
  --out          parquet with one column, q_norm
"""
import argparse
import time, os
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(
    description="Unique normalized questions of the extraction output.")
parser.add_argument("--by-question", required=True,
                    help="question table written by 12_merge_extractions.py")
parser.add_argument("--leak-list", required=True,
                    help="leak exclusion list written by 15_leak_exclusion_list.py")
parser.add_argument("--out", required=True, help="output parquet")
args = parser.parse_args()

QUESTIONS = args.by_question
LEAK  = args.leak_list
UNIQ  = args.out
TMP   = f"{UNIQ}.tmp"
BATCH = 500_000


def q_norm_of(s: pd.Series) -> pd.Series:
    """Exact normalization, shared by every step that matches questions; do not change."""
    return s.astype(str).str.strip().str.lower().str.replace(r"\s+", " ", regex=True)


print("=" * 78)
print("unique normalized questions")
print("=" * 78)
t0 = time.time()

leak = pq.read_table(LEAK, columns=["final_episode_id"]).column(0).to_pandas()
leak_h = np.unique(pd.util.hash_pandas_object(leak, index=False).to_numpy(np.uint64))
print(f"leak-exclusion ids: {len(leak):,}")

# ---------- PASS 1: stream q_norm to a single-column temp parquet + collect hashes -----
w = None
hash_parts = []
count = 0
n_dropped = 0
n_leak_dropped = 0
pf = pq.ParquetFile(QUESTIONS)
scanned = 0
for b in pf.iter_batches(columns=["final_episode_id", "canonical_question"], batch_size=BATCH):
    df = b.to_pandas()
    scanned += len(df)
    h = pd.util.hash_pandas_object(df["final_episode_id"], index=False).to_numpy(np.uint64)
    n_pre_leak = len(df)
    df = df[~np.isin(h, leak_h)]
    n_leak_dropped += n_pre_leak - len(df)
    if not len(df):
        continue
    # Null questions are dropped before normalization, where astype(str) would turn them
    # into the text "none"; texts that are empty after normalization are dropped after it.
    n_before = len(df)
    df = df[df["canonical_question"].notna()]
    qn = q_norm_of(df["canonical_question"])
    keep = qn.str.len() > 0
    n_dropped += n_before - int(keep.sum())
    df = df[keep.values]
    qn = qn[keep]
    if not len(qn):
        continue
    count += len(qn)
    hash_parts.append(pd.util.hash_pandas_object(qn, index=False).to_numpy(np.uint64))
    t = pa.Table.from_pandas(pd.DataFrame({"q_norm": qn.astype("string")}),
                             preserve_index=False)
    if w is None:
        w = pq.ParquetWriter(TMP, t.schema)
    w.write_table(t)
    print(f"  scanned {scanned:,} | kept {count:,} | {time.time()-t0:.0f}s", flush=True)
if w:
    w.close()

all_h = np.concatenate(hash_parts)
del hash_parts
n_rows = len(all_h)
print(f"\npass 1 done: {n_rows:,} rows  [{time.time()-t0:.0f}s]")
print(f"  dropped in leak-excluded episodes: {n_leak_dropped:,}")
print(f"  dropped null/empty canonical_question: {n_dropped:,}")

# ---------- global dedup: ONE argsort over all hashes ---------------------------------
t1 = time.time()
order = np.argsort(all_h, kind="stable")
sh = all_h[order]
first = np.ones(len(sh), dtype=bool)
first[1:] = sh[1:] != sh[:-1]
uniq_pos = np.sort(order[first])          # global row positions of first occurrences
n_uniq = len(uniq_pos)
del all_h, order, sh, first
print(f"global dedup: {n_uniq:,} unique q_norm ({100*n_uniq/n_rows:.1f}%)  [{time.time()-t1:.0f}s]")

# ---------- PASS 2: pull those rows out of the temp parquet ---------------------------
t2 = time.time()
pf = pq.ParquetFile(TMP)
uw = None
offset = 0
written = 0
for b in pf.iter_batches(columns=["q_norm"], batch_size=BATCH):
    n = b.num_rows
    lo = np.searchsorted(uniq_pos, offset, side="left")
    hi = np.searchsorted(uniq_pos, offset + n, side="left")
    if hi > lo:
        idx = uniq_pos[lo:hi] - offset
        sel = b.column(0).take(pa.array(idx))
        t = pa.Table.from_arrays([sel], names=["q_norm"])
        if uw is None:
            uw = pq.ParquetWriter(UNIQ, t.schema)
        uw.write_table(t)
        written += len(idx)
    offset += n
    if offset % (BATCH * 8) == 0:
        print(f"  extract: {offset:,}/{n_rows:,} scanned | {written:,} unique written "
              f"| {time.time()-t2:.0f}s", flush=True)
if uw:
    uw.close()
os.remove(TMP)

print("\n--- RESULT ---")
print(f"  questions            : {n_rows:,}")
print(f"  unique q_norm        : {n_uniq:,}  ({100*n_uniq/n_rows:.1f}%)")
print(f"  written              : {written:,} -> {UNIQ}")
print(f"  wall time            : {time.time()-t0:.0f}s")
print(f"\n  -> starting value for the min_cluster_size sweep, about 0.25% of the unique texts: "
      f"~{int(round(n_uniq*0.0025/1000))*1000:,}")
print("=" * 78)
