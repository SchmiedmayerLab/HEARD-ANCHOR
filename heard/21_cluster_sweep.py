#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
HDBSCAN on the UMAP layout for one value of min_cluster_size, one run of the sweep.

min_cluster_size has no default: it depends on the corpus and is chosen from a sweep. The sweep
runs this script once per value on a grid set as shares of the number of unique questions,
then collates the runs with 22_sweep_summary.py and reads sampled questions per cluster with
23_cluster_inspection.py; the choice is made on that reading.

The other parameters are fixed: min_samples=10, metric euclidean on the layout coordinates.
prediction_data is off here; it is only needed for the final clustering.

Inputs:
  --layout            the layout written by 20_umap_layout.py (its --out-layout)
  --min-cluster-size  the value for this run
Outputs, in --out-dir:
  sweep_labels_mcs<value>.npy  one label per unique question, -1 for noise, int32
  sweep_stats_mcs<value>.json  cluster count, noise, cluster sizes, mean persistence, run time
"""
import argparse
import time, json
import numpy as np
import hdbscan

parser = argparse.ArgumentParser(
    description="HDBSCAN on the UMAP layout for one value of min_cluster_size.")
parser.add_argument("--layout", required=True, help="layout written by 20_umap_layout.py")
parser.add_argument("--min-cluster-size", required=True, type=int, help="value for this run")
parser.add_argument("--out-dir", required=True, help="directory for the labels and the stats")
args = parser.parse_args()

XY = args.layout
MCS = args.min_cluster_size
OUT_LAB = f"{args.out_dir}/sweep_labels_mcs{MCS}.npy"
OUT_JSON = f"{args.out_dir}/sweep_stats_mcs{MCS}.json"

print("=" * 78, flush=True)
print(f"HDBSCAN sweep, min_cluster_size = {MCS:,}", flush=True)
print("=" * 78, flush=True)
t0 = time.time()

X = np.load(XY)
n = X.shape[0]
print(f"points: {n:,} x {X.shape[1]} | writable={X.flags.writeable} [{time.time()-t0:.0f}s]",
      flush=True)

cl = hdbscan.HDBSCAN(min_cluster_size=MCS, min_samples=10, metric="euclidean",
                     core_dist_n_jobs=16, prediction_data=False)
labels = cl.fit_predict(X)
print(f"clustering done [{(time.time()-t0)/60:.1f} min]", flush=True)

noise = int((labels == -1).sum())
uniq, counts = np.unique(labels[labels >= 0], return_counts=True)
counts = np.sort(counts)[::-1]
stats = {
    "min_cluster_size": MCS,
    "n_points": int(n),
    "n_clusters": int(len(uniq)),
    "noise": noise,
    "noise_pct": round(100 * noise / n, 2),
    "largest_cluster": int(counts[0]) if len(counts) else 0,
    "largest_pct": round(100 * counts[0] / n, 2) if len(counts) else 0.0,
    "top10": [int(c) for c in counts[:10]],
    "median_cluster": int(np.median(counts)) if len(counts) else 0,
    "persistence_mean": round(float(np.mean(cl.cluster_persistence_)), 4),
    "runtime_min": round((time.time() - t0) / 60, 1),
}
np.save(OUT_LAB, labels.astype(np.int32))
with open(OUT_JSON, "w") as f:
    json.dump(stats, f, indent=2)

print("\n--- RESULT ---", flush=True)
for k, v in stats.items():
    print(f"  {k:<18}: {v}", flush=True)
print(f"\n  wrote {OUT_LAB}\n  wrote {OUT_JSON}", flush=True)
print("=" * 78, flush=True)
