#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Question-level noise and coherence samples for one value of min_cluster_size.

(1) Noise at two levels. The sweep reports noise over unique texts, where a rare phrasing counts
as noise even when its theme is common, because frequency is not part of the clustering input.
The script counts how often every unique text occurs in the question table and reports the
share of all questions whose text is unclustered as well.

(2) Coherence samples. The choice of min_cluster_size is not automatic. For the largest clusters,
ranked by questions, the script prints a seeded random sample of their texts, so that the
shortlisted values can be compared on whether each cluster reads as one theme.

The counting uses the rules of 16_unique_questions.py: rows without a canonical question or with
an empty normalized text are skipped, and every counted text must be found in the unique list;
the number of texts that are not found is printed and must be 0.

The output contains message text; keep it inside the secure environment.

Inputs:
  --sweep-dir         the --out-dir of 21_cluster_sweep.py
  --min-cluster-size  the sweep value to inspect
  --unique            the list written by 16_unique_questions.py (its --out)
  --question-table    the table written by 17_question_table.py (its --out)
  --n-clusters        largest clusters to show (default 15)
  --n-samples         texts sampled per cluster (default 12)
"""
import argparse
import time
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(
    description="Question-level noise and coherence samples for one value of min_cluster_size.")
parser.add_argument("--sweep-dir", required=True, help="--out-dir of 21_cluster_sweep.py")
parser.add_argument("--min-cluster-size", required=True, type=int, help="sweep value to inspect")
parser.add_argument("--unique", required=True,
                    help="unique question list written by 16_unique_questions.py")
parser.add_argument("--question-table", required=True,
                    help="question table written by 17_question_table.py")
parser.add_argument("--n-clusters", type=int, default=15, help="largest clusters to show")
parser.add_argument("--n-samples", type=int, default=12, help="texts sampled per cluster")
args = parser.parse_args()

UNIQ = args.unique
QUESTIONS = args.question_table
MCS = args.min_cluster_size
N_CL = args.n_clusters
N_S = args.n_samples
LAB = f"{args.sweep_dir}/sweep_labels_mcs{MCS}.npy"
SEED = 20260527
BATCH = 500_000


def q_norm_of(s: pd.Series) -> pd.Series:
    """Exact normalization, shared by every step that matches questions; do not change."""
    return s.astype(str).str.strip().str.lower().str.replace(r"\s+", " ", regex=True)


print("=" * 90)
print(f"inspection at min_cluster_size = {MCS:,}")
print("=" * 90)
t0 = time.time()

labels = np.load(LAB)
uq = pq.read_table(UNIQ, columns=["q_norm"]).column(0).to_pandas()
n = len(labels)
assert len(uq) == n, "row-count mismatch between labels and texts"

# ---- occurrences of every unique text in the question table ----------------------------
H = pd.util.hash_pandas_object(uq, index=False).to_numpy(np.uint64)
order = np.argsort(H, kind="stable")
Hs = H[order]
n_unmatched = 0
tot = np.zeros(n, dtype=np.int32)
pf = pq.ParquetFile(QUESTIONS)
for b in pf.iter_batches(columns=["canonical_question"], batch_size=BATCH):
    df = b.to_pandas()
    # Rows without a canonical question or with an empty normalized text are not in the unique
    # list; without this rule a search would return an insertion point and credit the
    # occurrence to a neighbouring text.
    df = df[df["canonical_question"].notna()]
    qn = q_norm_of(df["canonical_question"])
    qn = qn[qn.str.len() > 0]
    if not len(qn):
        continue
    bh = pd.util.hash_pandas_object(qn, index=False).to_numpy(np.uint64)
    pos = np.searchsorted(Hs, bh)
    # Only hashes that are present in the unique list are counted; the rest are reported.
    ok = pos < n
    ok[ok] &= (Hs[pos[ok]] == bh[ok])
    n_unmatched += int((~ok).sum())
    idx = order[pos[ok]]
    tot += np.bincount(idx, minlength=n).astype(np.int32)
print(f"occurrences counted: {int(tot.sum()):,} | unmatched hashes: {n_unmatched} (must be 0) "
      f"[{time.time()-t0:.0f}s]")

# ---- (1) question-level noise via the per-text occurrence counts -----------------------
q_total = int(tot.sum())
q_noise = int(tot[labels == -1].sum())
u_noise = int((labels == -1).sum())
print(f"\n--- NOISE AT TWO LEVELS ---")
print(f"  unique texts   : {u_noise:,} / {n:,} = {100*u_noise/n:.1f}%   (what the sweep reports)")
print(f"  corpus questions: {q_noise:,} / {q_total:,} = {100*q_noise/q_total:.1f}%   (the reportable number)")
print(f"  -> a rare phrasing is noise even when its theme is common, so the question-level")
print(f"     share is the one a reader needs; both are worth reporting, distinguished.")

# ---- cluster table ----------------------------------------------------------------------
df = pd.DataFrame({"cl": labels, "q": uq.values, "n_tot": tot})
real = df[df.cl >= 0]
g = real.groupby("cl").agg(texts=("q", "size"), questions=("n_tot", "sum")).reset_index()
g["q_share"] = 100 * g["questions"] / q_total
g = g.sort_values("questions", ascending=False)

print(f"\n--- {len(g)} CLUSTERS, ranked by corpus questions (top {N_CL}) ---")
print(f"{'cl':>5} {'texts':>10} {'questions':>12} {'%corpus':>8}")
for _, r in g.head(N_CL).iterrows():
    print(f"{int(r.cl):>5} {int(r.texts):>10,} {int(r.questions):>12,} "
          f"{r.q_share:>7.2f}%")

# ---- (2) seeded samples for the human reading -----------------------------------------
rng = np.random.default_rng(SEED)
print(f"\n--- COHERENCE SAMPLES ({N_S} per cluster, seed {SEED}) ---")
print("--- the samples contain message text: keep this output inside the secure environment ---")
for _, r in g.head(N_CL).iterrows():
    cl = int(r.cl)
    sub = real[real.cl == cl]
    take = sub.iloc[rng.choice(len(sub), size=min(N_S, len(sub)), replace=False)]
    print(f"\n=== cluster {cl} | {int(r.texts):,} texts | {int(r.questions):,} questions "
          f"({r.q_share:.2f}% of corpus) ===")
    for t in take["q"]:
        print(f"   - {str(t)[:150]}")

print(f"\n{'='*90}")
print(f"wall time {time.time()-t0:.0f}s")
print("JUDGEMENT: is each cluster ONE theme a clinician would name, or several fused?")
print("Compare the shortlisted settings on that question, then record the choice and why.")
print("=" * 90)
