#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Two-dimensional UMAP layout of the question embeddings, the display projection of the landscape
figure.

The clusters and families come from the ten-dimensional layout of heard/20_umap_layout.py; this
projection only positions the points for the picture. It uses the same neighbour graph, the same
n_neighbors, metric and seed, and min_dist 0.30 instead of 0.0, which spreads the points for
display. Two clusters can overlap here while being separated in ten dimensions, so the figure
shows the map's shape, not the quality of the clustering.

Neighbours the search could not find carry an index outside 0..n-1 and are set to -1 with an
infinite distance before the fit, as in heard/20_umap_layout.py.

Inputs:
  --embeddings  the matrix written by heard/18_embed_questions.py (its --out)
  --indices     the neighbour indices written by heard/19_knn_graph.py (its --out-indices)
  --dists       the neighbour distances written by heard/19_knn_graph.py (its --out-dists)
Output:
  --out-layout  .npy, n x 2, float32
"""
import argparse
import time
import numpy as np
import umap

parser = argparse.ArgumentParser(
    description="Two-dimensional UMAP layout of the question embeddings for the landscape figure.")
parser.add_argument("--embeddings", required=True,
                    help="matrix written by heard/18_embed_questions.py")
parser.add_argument("--indices", required=True,
                    help="neighbour indices written by heard/19_knn_graph.py")
parser.add_argument("--dists", required=True,
                    help="neighbour distances written by heard/19_knn_graph.py")
parser.add_argument("--out-layout", required=True, help="output .npy layout")
args = parser.parse_args()

EMB = args.embeddings
IDX = args.indices
DST = args.dists
OUT = args.out_layout

print("=" * 78, flush=True)
print("two-dimensional UMAP layout from the saved neighbour graph", flush=True)
print("=" * 78, flush=True)
t0 = time.time()

X = np.load(EMB)
knn_idx = np.load(IDX)
knn_dst = np.load(DST)
n = X.shape[0]
print(f"embeddings {X.shape} | knn {knn_idx.shape} [{time.time()-t0:.0f}s]", flush=True)

bad = (knn_idx >= n) | (knn_idx < 0)          # the sentinel repair of heard/20_umap_layout.py
print(f"sentinel repair: {int(bad.sum())} entries -> -1", flush=True)
knn_idx = knn_idx.astype(np.int32, copy=True); knn_idx[bad] = -1
knn_dst = knn_dst.astype(np.float32, copy=True); knn_dst[bad] = np.inf

XY = umap.UMAP(
    n_components=2,
    n_neighbors=30,
    min_dist=0.30,                 # display spacing; the clustering layout uses 0.0
    metric="cosine",
    random_state=20260527,
    precomputed_knn=(knn_idx, knn_dst, None),
    verbose=True,
).fit_transform(X)

np.save(OUT, XY.astype(np.float32, copy=False))
print(f"\nwrote {OUT}  shape {XY.shape}", flush=True)
print(f"wall time {(time.time()-t0)/60:.1f} min", flush=True)
print("=" * 78, flush=True)
