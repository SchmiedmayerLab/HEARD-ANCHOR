#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The evidence per cluster for naming the clusters and assigning them to families.

Three signals per cluster:
  (1) the category mix of the extracted question_type over all questions of the cluster. The
      nine categories come from the extraction, not from the embedding space, so this signal is
      independent of the clustering.
  (2) a keyword signature by log-odds against the corpus baseline, weighted by the logarithm of
      the term's count in the cluster. The vocabulary is built over the unique texts: English
      stop words removed, a minimum document frequency of 50, the 20,000 most frequent terms
      kept; the eight highest-scoring terms form the signature.
  (3) size and persistence, and a sample of 12 texts per cluster drawn with a fixed seed.

The family matching the dominant category is assigned unless keywords and samples show that the
dominant patient intent differs. Every such departure, and every cluster whose top category is
below 60 percent, is marked BORDERLINE with its category mix, and the alternative assignment is
recorded. The assignment itself is made by reading the text document, which carries a
FAMILY / ALT / NOTE line per cluster.

Inputs:
  --clustered-questions  the --out-questions of 24_final_clustering.py
  --clustered-unique     the --out-unique of 24_final_clustering.py
  --sweep-dir            the --out-dir of 21_cluster_sweep.py
  --min-cluster-size     the chosen value; its sweep stats supply the mean persistence
Outputs:
  --out-csv              one row per cluster with the signals
  --out-txt              the working document for the naming and the family assignment
"""
import argparse
import json, time
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import CountVectorizer

parser = argparse.ArgumentParser(
    description="The evidence base per cluster for naming and family assignment.")
parser.add_argument("--clustered-questions", required=True,
                    help="--out-questions of 24_final_clustering.py")
parser.add_argument("--clustered-unique", required=True,
                    help="--out-unique of 24_final_clustering.py")
parser.add_argument("--sweep-dir", required=True, help="--out-dir of 21_cluster_sweep.py")
parser.add_argument("--min-cluster-size", required=True, type=int, help="the chosen value")
parser.add_argument("--out-csv", required=True, help="output CSV, one row per cluster")
parser.add_argument("--out-txt", required=True, help="output text document for the reading")
args = parser.parse_args()

QF = args.clustered_questions
UNIQ_CL = args.clustered_unique
# min_cluster_size names the stats file and the header of the text document.
MCS = args.min_cluster_size
STATS = f"{args.sweep_dir}/sweep_stats_mcs{MCS}.json"
OUT_CSV = args.out_csv
OUT_TXT = args.out_txt
N_SAMPLE = 12
SEED = 20260527

print("=" * 84, flush=True)
print("cluster evidence base (three-signal protocol)", flush=True)
print("=" * 84, flush=True)
t0 = time.time()

# ---- signal 1: category mix, over ALL questions -----------------------------------------
qf = pq.read_table(QF, columns=["question_type", "cluster"]).to_pandas()
def cat(js):
    try:
        d = json.loads(js) if isinstance(js, str) else (js or {})
        return str(d.get("category", "other"))
    except Exception:
        return "unparseable"
qf["cat"] = qf["question_type"].map(cat)
print(f"category mix over {len(qf):,} questions [{time.time()-t0:.0f}s]", flush=True)

ct = pd.crosstab(qf["cluster"], qf["cat"])
ct_pct = (ct.div(ct.sum(axis=1), axis=0) * 100).round(1)
n_questions_total = len(qf)
del qf                                    # release the question table before vectorising
import gc; gc.collect()

# ---- signal 2: frequency-damped log-odds keywords, on unique texts ---------------------
uniq = pq.read_table(UNIQ_CL).to_pandas()
vec = CountVectorizer(max_features=20000, stop_words="english", min_df=50)
Xc = vec.fit_transform(uniq["q_norm"].astype(str).values)
terms = np.array(vec.get_feature_names_out())
tot = np.asarray(Xc.sum(axis=0)).ravel() + 1.0
print(f"vocabulary {len(terms):,} terms over {Xc.shape[0]:,} unique texts "
      f"[{time.time()-t0:.0f}s]", flush=True)

# ---- assemble ---------------------------------------------------------------------------
rng = np.random.default_rng(SEED)
persist = None
try:
    persist = json.load(open(STATS)).get("persistence_mean")
except Exception:
    pass

rows, blocks = [], []
for cid in sorted(c for c in uniq.cluster.unique() if c >= 0):
    m = (uniq.cluster == cid).values
    cnt = np.asarray(Xc[m].sum(axis=0)).ravel() + 1.0
    lo = np.log(cnt / cnt.sum()) - np.log(tot / tot.sum())
    score = lo * np.log1p(cnt)                       # frequency damping
    top = terms[np.argsort(-score)[:8]]
    mix = ct_pct.loc[cid].sort_values(ascending=False)
    top_cat, top_pct = mix.index[0], float(mix.iloc[0])
    n_q = int(ct.loc[cid].sum())
    rows.append({
        "cluster": cid,
        "n_questions": n_q,
        "n_unique": int(m.sum()),
        "pct_corpus": round(100 * n_q / n_questions_total, 2),
        "top_category": top_cat,
        "top_category_pct": top_pct,
        "borderline": "YES" if top_pct < 60 else "",
        "category_mix": " | ".join(f"{k} {v}%" for k, v in mix[:3].items()),
        "keywords": " ".join(top),
    })
    sub = uniq[m]
    take = sub.iloc[rng.choice(len(sub), size=min(N_SAMPLE, len(sub)), replace=False)]
    blocks.append((cid, n_q, top_cat, top_pct, " ".join(top),
                   [str(x)[:150] for x in take["q_norm"]]))

ev = pd.DataFrame(rows).sort_values("n_questions", ascending=False)
ev.to_csv(OUT_CSV, index=False)

order = {r.cluster: i for i, r in enumerate(ev.itertuples())}
blocks.sort(key=lambda b: order[b[0]])
with open(OUT_TXT, "w") as f:
    f.write(f"CLUSTER EVIDENCE, min_cluster_size {MCS:,}\n")
    f.write(f"{len(ev)} clusters | mean persistence {persist}\n")
    f.write("Decision rule: follow the dominant CATEGORY unless keywords and samples\n"
            "show the dominant PATIENT INTENT differs. Flag BORDERLINE if top category <60%,\n"
            "and record the second-choice family so the family-alt sensitivity arm exists.\n\n")
    for cid, n_q, tc, tp, kw, samples in blocks:
        f.write("=" * 84 + "\n")
        f.write(f"CLUSTER {cid} | {n_q:,} questions | top category {tc} {tp}%"
                f"{'  [BORDERLINE]' if tp < 60 else ''}\n")
        f.write(f"keywords: {kw}\n\n")
        for s in samples:
            f.write(f"   - {s}\n")
        f.write("\nFAMILY: ______________   ALT: ______________   NOTE: ______________\n\n")

print(f"\n--- RESULT ---", flush=True)
print(f"  clusters              : {len(ev)}", flush=True)
print(f"  borderline (<60% top) : {int((ev.borderline=='YES').sum())}", flush=True)
print(f"\n  wrote {OUT_CSV}", flush=True)
print(f"  wrote {OUT_TXT}   <- the working document for the family assignment", flush=True)
print(f"  wall time {(time.time()-t0)/60:.1f} min", flush=True)
print("=" * 84, flush=True)
