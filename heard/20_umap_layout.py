#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
UMAP layout of the question embeddings from the saved neighbour graph, the second half of the fit.

Reads the matrix written by 18_embed_questions.py and the graph written by 19_knn_graph.py and
fits UMAP with n_components=10, n_neighbors=30, min_dist=0.0, metric cosine and a fixed seed on
the CPU, passing the graph as precomputed_knn so the neighbour search is not repeated.

Neighbours the search could not find carry an index outside 0..n-1. umap-learn skips only the
index -1, so every such entry is set to -1 with an infinite distance before the fit: the edge is
dropped, not invented, and the point contributes fewer edges to the graph.

Inputs:
  --embeddings  the matrix written by 18_embed_questions.py (its --out)
  --indices     the neighbour indices written by 19_knn_graph.py (its --out-indices)
  --dists       the neighbour distances written by 19_knn_graph.py (its --out-dists)
Output:
  --out-layout  .npy, n x 10, float32
"""
import argparse
import time
import numpy as np
import umap

parser = argparse.ArgumentParser(
    description="UMAP layout of the question embeddings from the saved neighbour graph.")
parser.add_argument("--embeddings", required=True, help="matrix written by 18_embed_questions.py")
parser.add_argument("--indices", required=True, help="neighbour indices written by 19_knn_graph.py")
parser.add_argument("--dists", required=True, help="neighbour distances written by 19_knn_graph.py")
parser.add_argument("--out-layout", required=True, help="output .npy layout")
args = parser.parse_args()

EMB = args.embeddings
IDX = args.indices
DST = args.dists
OUT_XY = args.out_layout

print("=" * 78, flush=True)
print("UMAP layout from the saved neighbour graph", flush=True)
print("=" * 78, flush=True)
t0 = time.time()

X = np.load(EMB)                      # writable + C-contiguous (numba needs this)
knn_idx = np.load(IDX)
knn_dst = np.load(DST)
n = X.shape[0]
print(f"embeddings {X.shape} | knn {knn_idx.shape} [{time.time()-t0:.0f}s]", flush=True)

bad = (knn_idx >= n) | (knn_idx < 0)
n_bad = int(bad.sum())
rows_bad = int(bad.any(axis=1).sum())
print(f"\nsentinel repair: {n_bad:,} entries in {rows_bad:,} rows "
      f"({100*rows_bad/n:.4f}% of points) remapped to -1", flush=True)
knn_idx = knn_idx.astype(np.int32, copy=True)
knn_idx[bad] = -1
knn_dst = knn_dst.astype(np.float32, copy=True)
knn_dst[bad] = np.inf          # umap ignores these alongside the -1 index

reducer = umap.UMAP(
    n_components=10,
    n_neighbors=30,
    min_dist=0.0,
    metric="cosine",
    random_state=20260527,
    precomputed_knn=(knn_idx, knn_dst, None),
    verbose=True,
)
XY = reducer.fit_transform(X)
print(f"\nUMAP done: {XY.shape} [{(time.time()-t0)/60:.1f} min]", flush=True)

np.save(OUT_XY, XY.astype(np.float32, copy=False))
print(f"wrote {OUT_XY}", flush=True)
print(f"\n  points {XY.shape[0]:,} | dims {XY.shape[1]} | wall {(time.time()-t0)/60:.1f} min", flush=True)
print("=" * 78, flush=True)
