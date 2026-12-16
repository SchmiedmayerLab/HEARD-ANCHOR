#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Cluster pairs in embedding space: how far apart is each pair of cluster centroids?

For every pair of clusters of the map the script computes the cosine between their centroids and its rank among all pairs, with
the family of each, and writes the table.

It prints:
  1. for a named check pair, the cosine and its rank, and the nearest neighbour of each cluster
     with that neighbour's family
  2. the within-family and between-family cosine distributions, so a single pair can be read
     against the contrast rather than in isolation
  3. the ten most distant pairs within one family

The rank is the figure that matters: two clusters can be 0.4 apart and still be each other's
nearest neighbours if everything else is further, so a cosine is read against its distribution.

Centroids are accumulated in chunks over the embedding matrix and renormalised onto the unit
sphere, since the embeddings are L2-normalised and their mean is not. Clusters are addressed by
the names in the family file of this study; the map keeps all 115 clusters.

Inputs:
  --embeddings        the --out of heard/18_embed_questions.py
  --clustered-unique  the --out-unique of heard/24_final_clustering.py
  --families          the manual family assignment (heard/examples/cluster_families.csv shows the
                      format)
Output:
  --out               CSV, one row per cluster pair: clusters, cosine, names, families, same
                      family, rank (1 = closest)
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(description="Cluster pairs in embedding space.")
parser.add_argument("--embeddings", required=True, help="--out of heard/18_embed_questions.py")
parser.add_argument("--clustered-unique", required=True,
                    help="--out-unique of heard/24_final_clustering.py")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--out", required=True, help="output CSV")
args = parser.parse_args()

EMB = args.embeddings
UNIQ = args.clustered_unique
FAM = args.families
OUT = args.out
CHUNK = 1_000_000

PAIR = ("Blood-pressure monitoring", "Anticoagulation")

for f in (EMB, UNIQ, FAM):
    if not os.path.exists(f):
        sys.exit(f"missing: {f}")

fam = pd.read_csv(FAM)
lab = pq.read_table(UNIQ, columns=["cluster"]).column("cluster").to_numpy()
X = np.load(EMB, mmap_mode="r")
if len(lab) != X.shape[0]:
    sys.exit(f"ABORT: {len(lab):,} labels against {X.shape[0]:,} rows")
print(f"{X.shape[0]:,} vectors, {X.shape[1]} dimensions, {fam.cluster.nunique()} clusters")

# centroids in chunks: the matrix does not fit in memory and a mean over a memmap read
# row by row would take hours
ids = np.sort(fam.cluster.unique())
idx = {c: i for i, c in enumerate(ids)}
acc = np.zeros((len(ids), X.shape[1]), dtype=np.float64)
cnt = np.zeros(len(ids), dtype=np.int64)
for s in range(0, X.shape[0], CHUNK):
    e = min(s + CHUNK, X.shape[0])
    xs, ls = np.asarray(X[s:e], dtype=np.float64), lab[s:e]
    keep = ls >= 0
    for c in np.unique(ls[keep]):
        if c not in idx:
            continue
        m = ls == c
        acc[idx[c]] += xs[m].sum(axis=0)
        cnt[idx[c]] += int(m.sum())
    print(f"  {e:,} of {X.shape[0]:,}", end="\r")
print()
if (cnt == 0).any():
    sys.exit(f"ABORT: {(cnt == 0).sum()} clusters have no vectors")
C = acc / cnt[:, None]
C /= np.linalg.norm(C, axis=1, keepdims=True)   # back onto the unit sphere

S = C @ C.T                                      # cosine, since rows are unit length
name = dict(zip(fam.cluster, fam.name))
family = dict(zip(fam.cluster, fam.family))

iu = np.triu_indices(len(ids), k=1)
pairs = pd.DataFrame({
    "a": [ids[i] for i in iu[0]], "b": [ids[j] for j in iu[1]], "cos": S[iu],
})
pairs["name_a"] = pairs.a.map(name); pairs["name_b"] = pairs.b.map(name)
pairs["fam_a"] = pairs.a.map(family); pairs["fam_b"] = pairs.b.map(family)
pairs["same_family"] = pairs.fam_a == pairs.fam_b
pairs = pairs.sort_values("cos", ascending=False).reset_index(drop=True)
pairs["rank_closest_first"] = np.arange(1, len(pairs) + 1)

def find(part):
    hit = fam[fam.name.str.lower().str.contains(part.lower(), regex=False)]
    if len(hit) != 1:
        sys.exit(f"'{part}' matches {len(hit)} clusters: {list(hit.name)}")
    return int(hit.cluster.iloc[0])

ca, cb = find(PAIR[0]), find(PAIR[1])
row = pairs[((pairs.a == ca) & (pairs.b == cb)) | ((pairs.a == cb) & (pairs.b == ca))].iloc[0]

print("\n" + "=" * 92)
print(f"{name[ca]}  against  {name[cb]}")
print("=" * 92)
print(f"  cosine                      {row.cos:.4f}")
print(f"  rank among all {len(pairs):,} pairs   {int(row.rank_closest_first):,}  "
      f"(1 = closest)")
print(f"  percentile                  {100 * row.rank_closest_first / len(pairs):.1f}  "
      f"of pairs are closer than this one is far")
print(f"  same family                 {row.same_family}  "
      f"({row.fam_a} / {row.fam_b})")

print("\n  nearest neighbour of each:")
for c in (ca, cb):
    r = pairs[(pairs.a == c) | (pairs.b == c)].iloc[0]
    other = r.b if r.a == c else r.a
    print(f"    {name[c][:34]:<36} -> {name[other][:34]:<36} {r.cos:.4f}  "
          f"[{family[other]}]")

print("\n" + "-" * 92)
print("within-family against between-family cosine")
print("-" * 92)
for flag, lbl in ((True, "same family"), (False, "different family")):
    d = pairs[pairs.same_family == flag].cos
    print(f"  {lbl:<20}n={len(d):>5}  median {d.median():.4f}  "
          f"IQR {d.quantile(.25):.4f} to {d.quantile(.75):.4f}")

print("\n" + "-" * 92)
print("the ten most distant same-family pairs")
print("-" * 92)
sf = pairs[pairs.same_family].tail(10).iloc[::-1]
for _, r in sf.iterrows():
    print(f"  {r.cos:.4f}  {r.name_a[:32]:<34} | {r.name_b[:32]:<34} [{r.fam_a}]")

pairs.to_csv(OUT, index=False)
print(f"\nwrote {OUT}  ({len(pairs):,} pairs)")
