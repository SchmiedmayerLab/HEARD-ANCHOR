#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Agreement between the seed runs of 25_seed_stability.py and the reference partition, separated
into its two parts.

The adjusted Rand index over all points combines two things: whether the themes themselves are
the same between runs, and whether the density boundary between a theme and a one-off concern
lies in the same place. With a large noise share the second alone moves the index. For every
seed run against the reference partition the script reports:

  1. the adjusted Rand index restricted to the points both runs assign to a cluster, which
     measures the themes alone
  2. the agreement on the noise boundary, the share of points clustered in both runs or
     unclustered in both
  3. the Jaccard overlap by best match over the 20 largest reference clusters, size-weighted

Inputs:
  --sweep-dir         the --out-dir of 21_cluster_sweep.py
  --min-cluster-size  the chosen value; its sweep labels are the reference partition
  --stability-dir     the --out-dir of 25_seed_stability.py
Output:
  --out               JSON with one record per seed
"""
import argparse
import glob, json, time
import numpy as np
from sklearn.metrics import adjusted_rand_score

parser = argparse.ArgumentParser(
    description="Decomposition of the seed stability result.")
parser.add_argument("--sweep-dir", required=True, help="--out-dir of 21_cluster_sweep.py")
parser.add_argument("--min-cluster-size", required=True, type=int, help="the chosen value")
parser.add_argument("--stability-dir", required=True, help="--out-dir of 25_seed_stability.py")
parser.add_argument("--out", required=True, help="output JSON")
args = parser.parse_args()

# min_cluster_size names the reference partition, as in 25_seed_stability.py.
MCS = args.min_cluster_size
REF = f"{args.sweep_dir}/sweep_labels_mcs{MCS}.npy"
OUT = args.out
TOP = 20

print("=" * 84, flush=True)
print("decomposing the stability result", flush=True)
print("=" * 84, flush=True)
t0 = time.time()

ref = np.load(REF)
n = len(ref)
files = sorted(glob.glob(f"{args.stability_dir}/stability_labels_seed*.npy"))
print(f"reference {n:,} points | {len(files)} seeds\n", flush=True)

ref_cl = ref >= 0
sizes = {c: int((ref == c).sum()) for c in np.unique(ref[ref_cl])}
big = [c for c, _ in sorted(sizes.items(), key=lambda kv: -kv[1])[:TOP]]

rows = []
for f in files:
    seed = int(f.split("seed")[1].split(".")[0])
    lab = np.load(f)
    lab_cl = lab >= 0

    both = ref_cl & lab_cl
    ari_all = adjusted_rand_score(ref, lab)
    ari_both = adjusted_rand_score(ref[both], lab[both])

    # noise boundary
    agree_noise = int((~ref_cl & ~lab_cl).sum())
    agree_clust = int(both.sum())
    ref_only = int((ref_cl & ~lab_cl).sum())     # clustered in ref, noise in seed
    seed_only = int((~ref_cl & lab_cl).sum())
    boundary_agree = 100 * (agree_noise + agree_clust) / n

    # per-cluster Jaccard via best match, on the largest reference clusters
    jac, wts = [], []
    for c in big:
        m = ref == c
        cand, cnt = np.unique(lab[m & lab_cl], return_counts=True)
        if len(cand) == 0:
            jac.append(0.0); wts.append(sizes[c]); continue
        b = cand[np.argmax(cnt)]
        inter = int((m & (lab == b)).sum())
        union = int(m.sum() + (lab == b).sum() - inter)
        jac.append(inter / union); wts.append(sizes[c])
    jw = float(np.average(jac, weights=wts))

    rows.append({"seed": seed, "ari_all": round(ari_all, 4), "ari_both_clustered": round(ari_both, 4),
                 "boundary_agreement_pct": round(boundary_agree, 2),
                 "ref_clustered_seed_noise": ref_only, "seed_clustered_ref_noise": seed_only,
                 "mean_jaccard_top20_weighted": round(jw, 4),
                 "min_jaccard_top20": round(float(min(jac)), 4)})
    print(f"seed {seed}: ARI all {ari_all:.3f} | ARI both-clustered {ari_both:.3f} | "
          f"boundary agree {boundary_agree:.1f}% | top-20 Jaccard {jw:.3f} "
          f"[{time.time()-t0:.0f}s]", flush=True)

a = np.array([r["ari_all"] for r in rows])
b = np.array([r["ari_both_clustered"] for r in rows])
j = np.array([r["mean_jaccard_top20_weighted"] for r in rows])

print("\n" + "-" * 84, flush=True)
print(f"  ARI, all points            : {a.mean():.3f}   ({a.min():.3f} to {a.max():.3f})", flush=True)
print(f"  ARI, both-clustered only   : {b.mean():.3f}   ({b.min():.3f} to {b.max():.3f})", flush=True)
print(f"  top-20 cluster Jaccard     : {j.mean():.3f}   ({j.min():.3f} to {j.max():.3f})", flush=True)
print("-" * 84, flush=True)

json.dump(rows, open(OUT, "w"), indent=2)
print(f"\nwrote {OUT}\nwall time {(time.time()-t0)/60:.1f} min", flush=True)
