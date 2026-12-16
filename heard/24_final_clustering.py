#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Final clustering at the chosen min_cluster_size, mapped onto every question.

(1) Re-fit. HDBSCAN is run again on the layout at the chosen value, with the parameters of the
sweep. It is deterministic given identical input and parameters, so the labels must reproduce
the sweep labels of that value exactly; the script checks this element by element and stops if
they differ.

(2) Map back. The labels belong to unique texts, but the unit of analysis is the question. Every
row of the question table is looked up by its normalized text in the unique list and receives
the label of that text: a cluster number, -1 for noise, or -2 if its normalized text is not in
the unique list.

Inputs:
  --layout            the layout written by 20_umap_layout.py (its --out-layout)
  --unique            the list written by 16_unique_questions.py (its --out)
  --sweep-dir         the --out-dir of 21_cluster_sweep.py
  --min-cluster-size  the chosen value; its sweep labels must be in --sweep-dir
  --question-table    the table written by 17_question_table.py (its --out)
Outputs:
  --out-unique        parquet with q_norm and cluster, one row per unique text
  --out-questions     the question table with a cluster column added
"""
import argparse
import time
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import hdbscan

parser = argparse.ArgumentParser(
    description="Final clustering at the chosen min_cluster_size, mapped onto every question.")
parser.add_argument("--layout", required=True, help="layout written by 20_umap_layout.py")
parser.add_argument("--unique", required=True,
                    help="unique question list written by 16_unique_questions.py")
parser.add_argument("--sweep-dir", required=True, help="--out-dir of 21_cluster_sweep.py")
parser.add_argument("--min-cluster-size", required=True, type=int, help="the chosen value")
parser.add_argument("--question-table", required=True,
                    help="question table written by 17_question_table.py")
parser.add_argument("--out-unique", required=True, help="output parquet, one row per unique text")
parser.add_argument("--out-questions", required=True, help="output parquet, one row per question")
args = parser.parse_args()

MCS = args.min_cluster_size
XY = args.layout
UNIQ = args.unique
SWEEP_LAB = f"{args.sweep_dir}/sweep_labels_mcs{MCS}.npy"
QUESTIONS = args.question_table
OUT_UNIQ = args.out_unique
OUT_Q = args.out_questions
BATCH = 500_000

print("=" * 84, flush=True)
print(f"finalize clustering at min_cluster_size = {MCS:,} and map onto all questions", flush=True)
print("=" * 84, flush=True)
t0 = time.time()

X = np.load(XY)
print(f"coordinates {X.shape} [{time.time()-t0:.0f}s]", flush=True)

cl = hdbscan.HDBSCAN(min_cluster_size=MCS, min_samples=10, metric="euclidean",
                     core_dist_n_jobs=16, prediction_data=False)
labels = cl.fit_predict(X)
print(f"re-fit done [{(time.time()-t0)/60:.1f} min]", flush=True)

# --- determinism check: the re-fit must reproduce the swept labels exactly ----------------
swept = np.load(SWEEP_LAB)
same = int((labels == swept).sum())
print(f"\ndeterminism check vs sweep labels: {same:,}/{len(labels):,} identical "
      f"({100*same/len(labels):.4f}%)", flush=True)
assert same == len(labels), ("re-fit did not reproduce the sweep labels; HDBSCAN should be "
                             "deterministic given identical input - investigate before proceeding")
print("HDBSCAN determinism confirmed: the locked labelling is reproducible.", flush=True)

# --- unique-level table -----------------------------------------------------------------
uq = pq.read_table(UNIQ, columns=["q_norm"]).column(0).to_pandas()
pq.write_table(pa.table({"q_norm": pa.array(uq, type=pa.large_string()),
                         "cluster": pa.array(labels.astype(np.int32))}), OUT_UNIQ)
print(f"wrote {OUT_UNIQ}", flush=True)

# --- map back onto every question via q_norm ---------------------------------------------
H = pd.util.hash_pandas_object(uq, index=False).to_numpy(np.uint64)
order = np.argsort(H, kind="stable")
Hs = H[order]
lab_sorted_src = labels

writer = None
n_rows = n_unmatched = 0
pf = pq.ParquetFile(QUESTIONS)
COLS = ["final_episode_id", "pat_map_id", "both_direction", "parse_mode",
        "canonical_question", "mentioned_specifics", "question_type",
        "provider_answer", "answer_status", "q_norm"]
for b in pf.iter_batches(columns=COLS, batch_size=BATCH):
    t = pa.Table.from_batches([b])
    qn = t.column("q_norm").to_pandas()
    bh = pd.util.hash_pandas_object(qn, index=False).to_numpy(np.uint64)
    pos = np.searchsorted(Hs, bh)
    ok = pos < len(Hs)
    ok[ok] &= Hs[pos[ok]] == bh[ok]
    lab = np.full(len(qn), -2, dtype=np.int32)          # -2: q_norm not in the unique list
    lab[ok] = lab_sorted_src[order[pos[ok]]]
    n_unmatched += int((~ok).sum())
    t = t.append_column("cluster", pa.array(lab))
    if writer is None:
        writer = pq.ParquetWriter(OUT_Q, t.schema)
    writer.write_table(t)
    n_rows += t.num_rows
    print(f"  mapped {n_rows:,} questions | {time.time()-t0:.0f}s", flush=True)
if writer:
    writer.close()

# --- summary ------------------------------------------------------------------------------
q = pq.read_table(OUT_Q, columns=["cluster"]).to_pandas()
n_noise = int((q["cluster"] == -1).sum())
n_clustered = int((q["cluster"] >= 0).sum())
print("\n--- RESULT ---", flush=True)
print(f"  questions            : {len(q):,}", flush=True)
print(f"  unmatched (no q_norm): {n_unmatched:,}", flush=True)
print(f"  clustered            : {n_clustered:,} ({100*n_clustered/len(q):.1f}%)", flush=True)
print(f"  unclustered (noise)  : {n_noise:,} ({100*n_noise/len(q):.1f}%)", flush=True)
print(f"  clusters             : {int(q.loc[q.cluster>=0,'cluster'].nunique())}", flush=True)
print(f"\n  wrote {OUT_Q}", flush=True)
print(f"  wall time {(time.time()-t0)/60:.1f} min", flush=True)
print("=" * 84, flush=True)
