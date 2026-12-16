#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Readings from the cluster files: the figures the paper takes from the map itself.

  - clinically defined against function-defined clusters: a cluster is function-defined when its
    dominant extraction category holds at least 60 percent of its questions, clinically defined
    otherwise
  - the share of clustered questions in the ten largest clusters, and in the smallest half
  - the ten largest clusters with their share of the clustering base and their family, and
    how many of the ten sit in an operational family and in the symptom family
  - emergent clusters, those with at least 90 percent of their questions from 2020 on: their
    count and combined size against the share of all clustered questions from 2020 on, and the
    cluster with the smallest share from 2020 on
  - whether the assigned family follows the dominant category: "followed" means the family is
    one the category implies by the table CAT_IMPLIES below, "departed" that it is not; the
    departed clusters are listed with whether they are borderline
  - the embedding matrix walked in full: rows with NaN, with zero norm, and with a norm off 1
  - the answer status of clustered questions in episodes with a clinician turn, and the count of
    answered pairs
  - the example pair of the geometry: weight management and diet, each against CPAP equipment,
    with the cosine, the rank among all pairs and the share of pairs farther apart, beside the
    same-family and different-family medians

The rule for the families is written here where anyone can see and change it. The clustering
base of the ten largest clusters is the question records whose canonical text is present
after trimming, the same rule as in 14_questions_per_period.py. Clusters are addressed by the
names in the family file of this study.

Inputs:
  --families    the manual family assignment (heard/examples/cluster_families.csv shows the
                format)
  --evidence    the --out-csv of heard/27_cluster_evidence.py
  --questions   the --out-questions of heard/24_final_clustering.py
  --episodes    the --out of 01_episode_stage_export.py
  --pairs       the --out of 08_cluster_pair_geometry.py
  --embeddings  the --out of heard/18_embed_questions.py
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(description="Readings from the cluster files.")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--evidence", required=True, help="--out-csv of heard/27_cluster_evidence.py")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--pairs", required=True, help="--out of 08_cluster_pair_geometry.py")
parser.add_argument("--embeddings", required=True, help="--out of heard/18_embed_questions.py")
args = parser.parse_args()

FAM = args.families
EVD = args.evidence
PAIRS = args.pairs
EMB = args.embeddings
QF = args.questions
ES = args.episodes
t0 = time.time()

for p in [FAM, EVD, QF, ES, PAIRS, EMB]:
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
fam = pd.read_csv(FAM)
evd = pd.read_csv(EVD)
# columns are checked by name before any use: a CSV with the right name and the wrong shape is
# the same fault as a parquet with a missing column
NEED = {FAM: ["cluster", "name", "family", "n_questions"],
        EVD: ["cluster", "top_category", "top_category_pct", "borderline"]}
for path, df in [(FAM, fam), (EVD, evd)]:
    miss = [c for c in NEED[path] if c not in df.columns]
    if miss:
        sys.exit(f"ABORT: {os.path.basename(path)} lacks {miss}; found {list(df.columns)}.")
evd = (evd[NEED[EVD]].merge(fam[["cluster", "name", "family", "n_questions"]], on="cluster",
                            how="inner").rename(columns={"name": "cluster_name"}))
if len(evd) != len(fam):
    sys.exit(f"ABORT: the evidence covers {len(evd)} of the {len(fam)} clusters of the family "
             "file.")
n = len(fam)
clustered = int(fam.n_questions.sum())
print("=" * 84, flush=True)
print(f"readings from the cluster files: {n} clusters, {clustered:,} clustered questions",
      flush=True)
print("=" * 84, flush=True)

# the question records with their episode year: the clustering base, the years of the emergent
# clusters and the answer status are all read from the same table
qq = pq.read_table(QF, columns=["final_episode_id", "cluster", "answer_status", "both_direction",
                                "canonical_question"]).to_pandas()
yr = pq.read_table(ES, columns=["final_episode_id", "episode_year"]).to_pandas()
if yr.final_episode_id.duplicated().any():
    sys.exit("ABORT: an episode appears more than once in the episode export.")
qq = qq.merge(yr, on="final_episode_id", how="left")
if qq.episode_year.isna().any():
    sys.exit("ABORT: some questions find no episode.")
txt = qq.canonical_question
CORPUS_Q = int((txt.notna() & (txt.astype(str).str.strip() != "")).sum())

# ------------------------------------------------------------------ A1
theme = int((evd.top_category_pct < 60).sum())
print(f"\nclinically defined (top category < 60%): {theme}   function-defined: {n - theme}",
      flush=True)

# ------------------------------------------------------------------ A2
s = fam.sort_values("n_questions", ascending=False).reset_index(drop=True)
top10 = 100 * s.n_questions.head(10).sum() / clustered
half = n // 2
small = 100 * s.n_questions.tail(half).sum() / clustered
print(f"\nten largest hold {top10:.1f}% of clustered questions", flush=True)
print(f"     smallest {half} together hold {small:.1f}%", flush=True)

# ------------------------------------------------------------------ A3
# the characterisation uses the family: "operational" is the three operational families,
# "symptom" the symptom family
OPERATIONAL = {"ACCESS to care", "ADMINISTRATION and coverage", "MEDICATION supply"}
SYMPTOM = {"SYMPTOMS and conditions"}
top = s.head(10)
print(f"\nthe ten largest clusters   (percentages of {CORPUS_Q:,})", flush=True)
for r in top.itertuples():
    print(f"     {int(r.n_questions):>9,}  {100*r.n_questions/CORPUS_Q:5.2f}  {r.name:<44} {r.family}",
          flush=True)
n_op = int(top.family.isin(OPERATIONAL).sum())
n_sy = int(top.family.isin(SYMPTOM).sum())
print(f"     operational families among the ten: {n_op}; symptoms and conditions: {n_sy}",
      flush=True)

# ------------------------------------------------------------------ A7
cq = qq[qq.cluster >= 0]
late = cq.groupby("cluster").episode_year.apply(lambda y: 100 * (y >= 2020).mean())
evd["pct_from_2020"] = evd.cluster.map(late)
em = evd[evd.pct_from_2020 >= 90].sort_values("pct_from_2020", ascending=False)
base = 100 * (cq.episode_year >= 2020).mean()
print(f"\nemergent clusters, >= 90% of questions from 2020 on", flush=True)
for r in em.itertuples():
    print(f"     {int(r.n_questions):>9,}  {r.pct_from_2020:5.1f}%  {r.cluster_name}", flush=True)
print(f"     count {len(em)}, together {int(em.n_questions.sum()):,} questions, corpus baseline "
      f"{base:.1f}%", flush=True)
lo = evd.loc[evd.pct_from_2020.idxmin()]
print(f"     smallest share from 2020 on: {lo.pct_from_2020:.1f}%  ({lo.cluster_name})", flush=True)

# ------------------------------------------------------------------ A8
CAT_IMPLIES = {
    "appointment_or_referral": {"ACCESS to care"},
    "medication":              {"MEDICATION therapy", "MEDICATION supply"},
    "test_or_results":         {"DIAGNOSTICS laboratory", "DIAGNOSTICS imaging"},
    "administrative":          {"ADMINISTRATION and coverage"},
    "symptom":                 SYMPTOM,
    "preventive_care":         {"SCREENING and prevention"},
    "treatment_plan":          {"TREATMENT planning and urgent concerns", "PROCEDURES and interventions"},
    "self_management":         {"MONITORING, DEVICES and self-management"},
}
unknown = sorted(set(evd.top_category) - set(CAT_IMPLIES))
if unknown:
    print(f"\n     *** top categories with no implied family: {unknown} ***", flush=True)
followed = evd.apply(lambda r: r.family in CAT_IMPLIES.get(r.top_category, set()), axis=1)
dep = evd[~followed]
dep_border = int((dep.borderline == "YES").sum())
print(f"\nassignment followed the top category: {int(followed.sum())}; departed: {len(dep)}, "
      f"of which borderline: {dep_border}", flush=True)
print(f"     departed and NOT borderline ({len(dep) - dep_border}):", flush=True)
for r in dep[dep.borderline != "YES"].itertuples():
    print(f"        {r.top_category:<24} {r.top_category_pct:5.1f}%  -> {r.family:<40} {r.cluster_name}",
          flush=True)

# ------------------------------------------------------------------ A9
X = np.load(EMB, mmap_mode="r")
N, D = X.shape
nan = zero = off = 0
step = 500_000
for i in range(0, N, step):
    blk = np.asarray(X[i:i + step], dtype=np.float32)
    nan += int(np.isnan(blk).any(axis=1).sum())
    nrm = np.linalg.norm(blk, axis=1)
    zero += int((nrm == 0).sum())
    off += int((np.abs(nrm - 1.0) > 1e-3).sum())
print(f"\nfull-matrix check over {N:,} x {D}: NaN rows {nan}, zero-norm {zero}, "
      f"off-norm (|L2-1| > 1e-3) {off}   [{time.time()-t0:.0f}s]", flush=True)
# ------------------------------------------------------------------ A12
# the denominator is the clustered questions in episodes with a clinician turn: cluster >= 0 and
# both_direction == 1; the same two columns, read with the status, give the three shares and the
# count of answered pairs
bi = qq[(qq.cluster >= 0) & (qq.both_direction == 1)]
n_bi = len(bi)
vc = bi.answer_status.value_counts()
print(f"\nclustered questions in bidirectional episodes: {n_bi:,}", flush=True)
for st_ in ["answered", "deferred", "not_answered"]:
    c = int(vc.get(st_, 0))
    print(f"     {st_:<14}{c:>12,}   {100*c/n_bi:5.1f}%", flush=True)
other = n_bi - sum(int(vc.get(k, 0)) for k in ["answered", "deferred", "not_answered"])
if other:
    print(f"     *** {other:,} questions carry a status outside the three labels ***", flush=True)
# ------------------------------------------------------------------ A13
# the example pair of the geometry: weight management and diet are both read against CPAP, so the
# choice of the example is made on the numbers
pg = pd.read_csv(PAIRS)          # name_a, name_b, cos, same_family, fam_a, fam_b
C = "CPAP equipment and supplies"
print(f"\npair geometry over {len(pg):,} pairs", flush=True)
for W in ["Weight and weight management", "Diet and nutrition"]:
    hit = pg[((pg.name_a == W) & (pg.name_b == C)) | ((pg.name_a == C) & (pg.name_b == W))]
    if len(hit):
        cosv = float(hit.cos.iloc[0])
        rank = int((pg.cos > cosv).sum()) + 1
        far = 100 * (pg.cos < cosv).sum() / len(pg)
        print(f"     {W} / {C}: cosine {cosv:.4f}, rank {rank:,} of {len(pg):,}, "
              f"{far:.1f}% of pairs farther apart; "
              f"families {hit.fam_a.iloc[0]} / {hit.fam_b.iloc[0]}",
              flush=True)
    else:
        print(f"     *** {W} / {C} not found ***", flush=True)
same = pg[pg.same_family.astype(bool)]; diff = pg[~pg.same_family.astype(bool)]
print(f"     same-family median {same.cos.median():.4f} (n {len(same):,}); "
      f"different-family median {diff.cos.median():.4f} (n {len(diff):,})", flush=True)
