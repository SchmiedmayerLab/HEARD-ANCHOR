#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Seed stability of the clustering, one full run for one seed.

The question is whether the map itself depends on the random seed, so each run repeats the
whole chain on all points rather than on a subsample: neighbour search, UMAP layout and HDBSCAN
at the chosen min_cluster_size. The seed enters at two points and both vary, the neighbour search
and the layout optimisation; HDBSCAN is deterministic and inherits the variation. Everything else
is held identical to the reference run: n_neighbors=30, min_dist=0.0, cosine, 10 components,
min_samples=10, euclidean.

Each run is compared with the sweep labels at the same min_cluster_size by the adjusted Rand
index. The script is run once per seed; the seeds used were 20260528 to 20260532, which differ
from the layout seed of the reference run.

Inputs:
  --embeddings        the matrix written by 18_embed_questions.py (its --out)
  --sweep-dir         the --out-dir of 21_cluster_sweep.py
  --min-cluster-size  the chosen value; its sweep labels are the reference partition
  --seed              the seed of this run
Outputs, in --out-dir:
  stability_labels_seed<seed>.npy  the labels of this run, int32
  stability_seed<seed>.json        adjusted Rand index against the reference, cluster count,
                                   noise, missing-neighbour repairs, run time
"""
import argparse
import time, json
import numpy as np
from sklearn.utils import check_random_state
from umap.umap_ import nearest_neighbors
import umap
import hdbscan
from sklearn.metrics import adjusted_rand_score

parser = argparse.ArgumentParser(
    description="Seed stability of the clustering, one full run for one seed.")
parser.add_argument("--embeddings", required=True, help="matrix written by 18_embed_questions.py")
parser.add_argument("--sweep-dir", required=True, help="--out-dir of 21_cluster_sweep.py")
parser.add_argument("--min-cluster-size", required=True, type=int, help="the chosen value")
parser.add_argument("--seed", required=True, type=int, help="seed of this run")
parser.add_argument("--out-dir", required=True, help="directory for the labels and the stats")
args = parser.parse_args()

EMB = args.embeddings
# min_cluster_size also names the reference partition, so the two cannot diverge.
MCS = args.min_cluster_size
REF_LAB = f"{args.sweep_dir}/sweep_labels_mcs{MCS}.npy"
SEED = args.seed
OUT_LAB = f"{args.out_dir}/stability_labels_seed{SEED}.npy"
OUT_JSON = f"{args.out_dir}/stability_seed{SEED}.json"

print("=" * 84, flush=True)
print(f"stability run, seed {SEED}", flush=True)
print("=" * 84, flush=True)
t0 = time.time()

X = np.load(EMB)
n = X.shape[0]
print(f"embeddings {X.shape} | writable={X.flags.writeable} [{time.time()-t0:.0f}s]", flush=True)

knn_idx, knn_dst, _ = nearest_neighbors(
    X, n_neighbors=30, metric="cosine", metric_kwds={}, angular=True,
    random_state=check_random_state(SEED), low_memory=True, use_pynndescent=True,
    n_jobs=1, verbose=True)
bad = (knn_idx >= n) | (knn_idx < 0)
n_bad = int(bad.sum())
knn_idx = knn_idx.astype(np.int32, copy=True); knn_idx[bad] = -1
knn_dst = knn_dst.astype(np.float32, copy=True); knn_dst[bad] = np.inf
print(f"kNN done [{(time.time()-t0)/60:.1f} min] | sentinel repairs {n_bad}", flush=True)

XY = umap.UMAP(n_components=10, n_neighbors=30, min_dist=0.0, metric="cosine",
               random_state=SEED, precomputed_knn=(knn_idx, knn_dst, None),
               verbose=True).fit_transform(X)
print(f"UMAP done [{(time.time()-t0)/60:.1f} min]", flush=True)
del X, knn_idx, knn_dst

labels = hdbscan.HDBSCAN(min_cluster_size=MCS, min_samples=10, metric="euclidean",
                         core_dist_n_jobs=16, prediction_data=False).fit_predict(XY)
np.save(OUT_LAB, labels.astype(np.int32))

ref = np.load(REF_LAB)
ari = float(adjusted_rand_score(ref, labels))
noise = int((labels == -1).sum())
n_cl = int(len(np.unique(labels[labels >= 0])))
stats = {"seed": SEED, "ari_vs_reference": round(ari, 4), "n_clusters": n_cl,
         "noise": noise, "noise_pct": round(100 * noise / n, 2),
         "sentinel_repairs": n_bad, "runtime_min": round((time.time() - t0) / 60, 1)}
with open(OUT_JSON, "w") as f:
    json.dump(stats, f, indent=2)

print("\n--- RESULT ---", flush=True)
for k, v in stats.items():
    print(f"  {k:<18}: {v}", flush=True)
print("=" * 84, flush=True)
