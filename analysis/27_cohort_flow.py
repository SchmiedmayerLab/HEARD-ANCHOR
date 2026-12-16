#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The cohort flow, step 2: the patients remaining after every step and the patients each step
removes, counted as distinct patients over one or two runs of the pipeline.

A condition holds for a patient when it holds in at least one run. The steps: patients in the
export; adults alive at export with at least one portal message (the cohort base), with those
without a message, those removed as deceased and the rest counted apart; the analytic frame,
with the patients of the base outside it split by whether they have a stage at the index date
and a medical advice request in any run, and those who have both but never in the same run;
patients stageable in at least one calendar year; patients with an included episode; patients
with at least one extracted need; patients with at least one clustered need.
Inputs:
  --patients   the table written by 27_cohort_flow.sql, exported as parquet, once per run
  --questions  the --out-questions of heard/24_final_clustering.py
Output:
  --out        CSV, one row per count
"""
import argparse

import pandas as pd
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(description="The counts of the cohort flow.")
parser.add_argument("--patients", nargs="+", required=True,
                    help="table of 27_cohort_flow.sql as parquet, once per run")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--out", required=True, help="output CSV")
args = parser.parse_args()

FLAGS = ["has_message", "advice_request", "removed_deceased", "in_base", "codable", "in_frame",
         "stageable_year", "included_episode"]
t = pd.concat([pq.read_table(p, columns=["pat_map_id"] + FLAGS).to_pandas()
               for p in args.patients], ignore_index=True)
u = t.groupby("pat_map_id")[FLAGS].any()
q = pq.read_table(args.questions, columns=["pat_map_id", "cluster"]).to_pandas()
need = set(q.pat_map_id)
clustered = set(q.pat_map_id[q.cluster >= 0])

base = u.in_base
out_of_frame = base & ~u.in_frame
stageable = u.in_frame & u.stageable_year
corpus = stageable & u.included_episode
with_need = corpus & u.index.isin(need)
with_cluster = with_need & u.index.isin(clustered)
rows = [
    ("patients in the export", len(u)),
    ("  without a portal message", int((~u.has_message).sum())),
    ("  removed as deceased", int((u.has_message & ~base & u.removed_deceased).sum())),
    ("  not in the base for another reason",
     int((u.has_message & ~base & ~u.removed_deceased).sum())),
    ("cohort base", int(base.sum())),
    ("  without a stage at the index date", int((out_of_frame & ~u.codable & u.advice_request).sum())),
    ("  without a medical advice request", int((out_of_frame & u.codable & ~u.advice_request).sum())),
    ("  without either", int((out_of_frame & ~u.codable & ~u.advice_request).sum())),
    ("  with both, in different runs", int((out_of_frame & u.codable & u.advice_request).sum())),
    ("analytic frame", int(u.in_frame.sum())),
    ("  not stageable in any calendar year", int((u.in_frame & ~u.stageable_year).sum())),
    ("stageable in at least one calendar year", int(stageable.sum())),
    ("  without an included episode", int((stageable & ~u.included_episode).sum())),
    ("with an included episode", int(corpus.sum())),
    ("  without an extracted need", int((corpus & ~u.index.isin(need)).sum())),
    ("with at least one extracted need", int(with_need.sum())),
    ("  without a clustered need", int((with_need & ~u.index.isin(clustered)).sum())),
    ("with at least one clustered need", int(with_cluster.sum())),
]
for name, n in rows:
    print(f"  {name:<46}{n:>12,}")
pd.DataFrame(rows, columns=["count", "patients"]).to_csv(args.out, index=False)
print(f"\n  wrote {args.out}")
