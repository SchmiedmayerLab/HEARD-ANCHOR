#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
k-nearest-neighbour graph of the question embeddings, the first half of the UMAP fit.

Reads the matrix written by 18_embed_questions.py and computes the 30 nearest neighbours of
every row under cosine distance with umap.umap_.nearest_neighbors, the function UMAP.fit uses
itself, with a fixed seed. The graph is saved so that the layout in 20_umap_layout.py can be
run and repeated without recomputing it.

The matrix is loaded fully rather than memory-mapped: the neighbour search needs a writable
array. Neighbours that the search could not find are marked with an index outside 0..n-1; the
script counts them, and the layout step removes them.

Inputs:
  --embeddings   the matrix written by 18_embed_questions.py (its --out)
Outputs:
  --out-indices  .npy, n x 30 neighbour indices
  --out-dists    .npy, n x 30 neighbour distances
"""
import argparse
import time
import numpy as np
from sklearn.utils import check_random_state
from umap.umap_ import nearest_neighbors

parser = argparse.ArgumentParser(
    description="k-nearest-neighbour graph of the question embeddings.")
parser.add_argument("--embeddings", required=True,
                    help="matrix written by 18_embed_questions.py")
parser.add_argument("--out-indices", required=True, help="output .npy with neighbour indices")
parser.add_argument("--out-dists", required=True, help="output .npy with neighbour distances")
args = parser.parse_args()

EMB = args.embeddings
OUT_IDX = args.out_indices
OUT_DST = args.out_dists
N_NEIGHBORS = 30
SEED = 20260527

print("=" * 78, flush=True)
print("k-nearest-neighbour graph of the question embeddings", flush=True)
print("=" * 78, flush=True)
t0 = time.time()

X = np.load(EMB)                      # full load: writable and C-contiguous
n = X.shape[0]
print(f"embeddings: {n:,} x {X.shape[1]} ({X.nbytes/1e9:.1f} GB) | writable={X.flags.writeable} "
      f"| C-contig={X.flags.c_contiguous} [{time.time()-t0:.0f}s]", flush=True)

knn_idx, knn_dst, _ = nearest_neighbors(
    X,
    n_neighbors=N_NEIGHBORS,
    metric="cosine",
    metric_kwds={},
    angular=True,                     # the value UMAP.fit sets for the cosine metric
    random_state=check_random_state(SEED),
    low_memory=True,
    use_pynndescent=True,
    n_jobs=1,                         # the fixed seed forces serial execution anyway
    verbose=True,
)
print(f"\nkNN done [{(time.time()-t0)/60:.1f} min] shapes {knn_idx.shape} {knn_dst.shape}", flush=True)

bad_high = int((knn_idx >= n).sum())
bad_neg = int((knn_idx < 0).sum())
rows_bad = int(((knn_idx >= n) | (knn_idx < 0)).any(axis=1).sum())
print("\n--- MISSING-NEIGHBOUR SENTINELS ---", flush=True)
print(f"  entries with index >= n : {bad_high:,}", flush=True)
print(f"  entries with index < 0  : {bad_neg:,}", flush=True)
print(f"  affected rows           : {rows_bad:,} of {n:,} ({100*rows_bad/n:.4f}%)", flush=True)
print(f"  non-finite distances    : {int((~np.isfinite(knn_dst)).sum()):,}", flush=True)

np.save(OUT_IDX, knn_idx)
np.save(OUT_DST, knn_dst)
print(f"\nwrote {OUT_IDX}\nwrote {OUT_DST}", flush=True)
print(f"wall time {(time.time()-t0)/60:.1f} min", flush=True)
print("=" * 78, flush=True)
