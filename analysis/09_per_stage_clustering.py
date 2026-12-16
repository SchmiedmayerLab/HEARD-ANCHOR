#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Cluster each stage separately at matched size, and compare the stages' maps.

Each stage is clustered on its own with the parameters of the joint run, and the five maps are
compared with one another.

Cluster count scales with n, so every stage is subsampled to the size of the smallest in distinct
texts, and min_cluster_size is scaled from the joint run's by the same proportion, with distinct
texts as the denominator, so the per-stage threshold is as strict as the joint one. FULL_N and
FULL_MCS are the joint run of heard/24_final_clustering.py on this study's data.

  1. thematic variety: at matched n and proportional min_cluster_size, the clusters each stage
     sustains and the share of its questions that fall into none
  2. each stage's texts as a distribution over the joint clusters, and the cosine between stages
  3. cross-stage transfer: fit on one stage, assign another stage's texts with the fitted model,
     and record the share that falls out as noise

The random draws of 2 precede those of 3 in one stream from a fixed seed, so 2 is part of what
3 computes. The comparison is between stages at matched size; it is not a comparison with the
joint map.

Inputs:
  --questions   the --out-questions of heard/24_final_clustering.py
  --episodes    the --out of 01_episode_stage_export.py
  --unique      the --out of heard/16_unique_questions.py, the row order of the embeddings
  --embeddings  the --out of heard/18_embed_questions.py
Output:
  --out-dir     per_stage_variety.csv, per_stage_joint_profile_cos.csv,
                per_stage_transfer_matrix.csv, per_stage_config.json
"""
import argparse
import time
import json
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import umap
import hdbscan

parser = argparse.ArgumentParser(description="Cluster each stage separately at matched size.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--unique", required=True, help="--out of heard/16_unique_questions.py")
parser.add_argument("--embeddings", required=True, help="--out of heard/18_embed_questions.py")
parser.add_argument("--out-dir", required=True, help="directory for the four outputs")
args = parser.parse_args()

EMB = args.embeddings
OUT_DIR = args.out_dir
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
SEED = 20260527
# The joint run's distinct texts and min_cluster_size. The denominator is distinct texts, the unit
# N_MATCH is counted in, so the per-stage threshold is exactly as strict as the joint one.
FULL_N, FULL_MCS = 18_009_341, 34_000

print("=" * 84, flush=True)
print("per-stage clustering, size-matched", flush=True)
print("=" * 84, flush=True)
t0 = time.time()

# The embeddings are on unique texts, one row per distinct q_norm in the order of the
# unique-question table, and each question is joined back to its row by q_norm.
q = pq.read_table(args.questions,
                  columns=["final_episode_id", "cluster", "q_norm"]).to_pandas()
q = q[(q.cluster >= 0) & q.q_norm.notna()]
ep = pq.read_table(args.episodes).to_pandas()
ep = ep.drop_duplicates(["final_episode_id"])
q = q.merge(ep[["final_episode_id", "ckm_stage"]],
            on=["final_episode_id"], how="inner")
q = q[q.ckm_stage.isin(STAGES)]
print(f"clustered question occurrences with a stage: {len(q):,} [{time.time()-t0:.0f}s]", flush=True)

uq = pq.read_table(args.unique,
                   columns=["q_norm"]).column(0).to_pandas()
pos = pd.Series(np.arange(len(uq), dtype=np.int64), index=uq.values)
print(f"unique question texts: {len(uq):,} [{time.time()-t0:.0f}s]", flush=True)

# The unit is the distinct text per stage, and the same text may occur at several stages, so the
# subsamples are not disjoint.
by_stage = {st: q.loc[q.ckm_stage == st, "q_norm"].unique() for st in STAGES}
sizes = pd.Series({st: len(v) for st, v in by_stage.items()}).reindex(STAGES)
N_MATCH = int(sizes.min())
MCS = max(2, int(round(FULL_MCS * N_MATCH / FULL_N)))
print(f"\ndistinct texts per stage: {dict(sizes)}")
print(f"  matched n per stage : {N_MATCH:,} (limited by {sizes.idxmin()})")
print(f"  min_cluster_size    : {MCS:,}  = {FULL_MCS:,} x {N_MATCH:,}/{FULL_N:,}, proportional")

X = np.load(EMB, mmap_mode="r")
print(f"\nembeddings {X.shape} [{time.time()-t0:.0f}s]", flush=True)

rng = np.random.default_rng(SEED)
models, results = {}, []
for st in STAGES:
    texts = by_stage[st]
    take = rng.choice(len(texts), N_MATCH, replace=False)
    ids = np.sort(pos.reindex(texts[take]).dropna().to_numpy().astype(np.int64))
    Xs = np.asarray(X[ids], dtype=np.float32)

    reducer = umap.UMAP(n_components=10, n_neighbors=30, min_dist=0.0,
                        metric="cosine", random_state=SEED, verbose=False)
    Y = reducer.fit_transform(Xs)
    cl = hdbscan.HDBSCAN(min_cluster_size=MCS, min_samples=10, metric="euclidean",
                         prediction_data=True, core_dist_n_jobs=-1).fit(Y)
    lab = cl.labels_
    k = int(lab.max()) + 1
    models[st] = dict(reducer=reducer, cl=cl, lab=lab)
    results.append((st, k, 100 * float((lab < 0).mean())))
    print(f"  {st}: {k:>3} clusters | noise {100*(lab<0).mean():>5.1f}% "
          f"[{time.time()-t0:.0f}s]", flush=True)

print("\n--- 1. THEMATIC VARIETY at matched n and matched MCS ---")
print(f"{'stage':<10}{'clusters':>10}{'noise':>9}")
for st, k, nz in results:
    print(f"{st:<10}{k:>10}{nz:>8.1f}%")
ks = [k for _, k, _ in results]
print(f"\n  cluster count ranges {min(ks)} to {max(ks)}")

# --- 2. each stage's texts over the joint clusters -----------------------------------------
# Separately fitted maps assign their own identifiers, so they cannot be set side by side without a
# common reference. The joint map is one: every stage's questions carry its clusters, so each
# stage's texts as a distribution over them puts the stages into the same coordinates.
print(f"\n--- 2. EACH STAGE'S CLUSTERS EXPRESSED IN THE JOINT "
      f"{len(set(int(c) for c in q.cluster.unique()))}-CLUSTER VOCABULARY ---")
joint = q.drop_duplicates("q_norm").set_index("q_norm")["cluster"]
prof = {}
for st in STAGES:
    texts = by_stage[st]
    take = rng.choice(len(texts), N_MATCH, replace=False)
    sub = pd.Series(texts[take])
    jc = joint.reindex(sub).dropna().astype(int)
    v = np.bincount(jc.to_numpy(), minlength=int(joint.max()) + 1).astype(float)
    prof[st] = v / v.sum()
P = np.vstack([prof[st] for st in STAGES])
print("  cosine similarity between stage profiles over the joint clusters")
print(f"{'':<10}" + "".join(f"{x[-1]:>9}" for x in STAGES))
Pn = P / np.linalg.norm(P, axis=1, keepdims=True)
S = Pn @ Pn.T
for i, a in enumerate(STAGES):
    print(f"{a:<10}" + "".join(f"{S[i, j]:>9.3f}" for j in range(len(STAGES))), flush=True)
pd.DataFrame(S, index=STAGES, columns=STAGES).to_csv(f"{OUT_DIR}/per_stage_joint_profile_cos.csv")

print("\n--- 3. CROSS-STAGE TRANSFER ---")
print("  share of the column stage's questions falling out as noise under the row stage's model")
print(f"{'fit on':<10}" + "".join(f"{x[-1]:>9}" for x in STAGES))
T = np.zeros((len(STAGES), len(STAGES)))
for i, a in enumerate(STAGES):
    row = f"{a:<10}"
    for j, b in enumerate(STAGES):
        if a == b:
            T[i, j] = 100 * float((models[a]["lab"] < 0).mean())
        else:
            tb = by_stage[b]
            pick = rng.choice(len(tb), min(50_000, len(tb)), replace=False)
            idb = np.sort(pos.reindex(tb[pick]).dropna().to_numpy().astype(np.int64))
            Yb = models[a]["reducer"].transform(np.asarray(X[idb], dtype=np.float32))
            lb, _ = hdbscan.approximate_predict(models[a]["cl"], Yb)
            T[i, j] = 100 * float((lb < 0).mean())
        row += f"{T[i, j]:>8.1f}%"
    print(row, flush=True)

pd.DataFrame(results, columns=["stage", "n_clusters", "noise_pct"]).to_csv(
    f"{OUT_DIR}/per_stage_variety.csv", index=False)
pd.DataFrame(T, index=STAGES, columns=STAGES).to_csv(f"{OUT_DIR}/per_stage_transfer_matrix.csv")
json.dump({"n_matched": N_MATCH, "mcs": MCS, "seed": SEED,
           "distinct_texts_per_stage": {k: int(v) for k, v in sizes.items()}},
          open(f"{OUT_DIR}/per_stage_config.json", "w"), indent=2)
print("\nwrote per_stage_variety.csv, per_stage_transfer_matrix.csv, "
      "per_stage_joint_profile_cos.csv, per_stage_config.json")
print(f"wall time {(time.time()-t0)/60:.1f} min", flush=True)
