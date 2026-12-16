#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Evaluation of the coronary calcium score extraction against a manual reading of the sampled
reports, at the threshold of 100 that enters the staging.
The extraction is positive when the extracted score is 100 or more and negative otherwise, a
report without an extracted score included. The reference is positive when the reader found a
total score in the report and it is 100 or more. Every sampled report counts with the weight of
its stratum, the reports of the stratum in the frame over the reports of the stratum in the
sample, which carries the sample back to all reports.
The script prints the cells per stratum and sensitivity, specificity and the positive and
negative predictive value with percentile intervals from a stratified bootstrap: the reports are
resampled with replacement within each stratum to the stratum's own size, 2,000 times, seed
20260824; the weights stay fixed.
Inputs:
  --key        the key of 25_cac_validation_sample.sql as CSV: audit_id, stratum, agatston
  --reference  the reading as CSV: audit_id, ref_has_total (yes or no), ref_value
  --frame      the reports per stratum of 25_cac_validation_sample.sql as CSV: stratum, frame_n
Output:
  --out        CSV, one row per metric: estimate, interval and bootstrap standard error
"""
import argparse
import sys

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description="Validation of the coronary calcium extraction.")
parser.add_argument("--key", required=True, help="key of 25_cac_validation_sample.sql (CSV)")
parser.add_argument("--reference", required=True, help="the manual reading (CSV)")
parser.add_argument("--frame", required=True, help="reports per stratum in the frame (CSV)")
parser.add_argument("--out", required=True, help="output CSV")
args = parser.parse_args()

SEED, DRAWS, THRESHOLD = 20260824, 2000, 100

key = pd.read_csv(args.key)
ref = pd.read_csv(args.reference, dtype={"ref_has_total": str})
d = key.merge(ref, on="audit_id", how="inner").sort_values("audit_id").reset_index(drop=True)
if len(d) != len(key) or len(d) != len(ref) or d.audit_id.duplicated().any():
    sys.exit("key and reference do not hold the same reports once each")
if not d.ref_has_total.isin(["yes", "no"]).all():
    sys.exit("ref_has_total must be yes or no")
d["ext"] = d.agatston.fillna(-1).astype(float) >= THRESHOLD
d["ref"] = (d.ref_has_total == "yes") & (pd.to_numeric(d.ref_value, errors="coerce") >= THRESHOLD)
frame = pd.read_csv(args.frame).set_index("stratum").frame_n
strata = sorted(d.stratum.unique())
if not set(strata) <= set(frame.index):
    sys.exit(f"strata without a frame count: {sorted(set(strata) - set(frame.index))}")
base = {s: (d[d.stratum == s].ref.to_numpy(), d[d.stratum == s].ext.to_numpy()) for s in strata}
W = {s: float(frame[s]) / len(base[s][0]) for s in strata}

print(f"  {len(d)} reports; reference with a total score {int((d.ref_has_total == 'yes').sum())}\n")
print(f"  {'stratum':<26}{'n':>5}{'TP':>5}{'FP':>5}{'FN':>5}{'TN':>5}{'frame':>9}{'weight':>9}")
for s in strata:
    r, e = base[s]
    print(f"  {s:<26}{len(r):>5}{int((r & e).sum()):>5}{int((~r & e).sum()):>5}"
          f"{int((r & ~e).sum()):>5}{int((~r & ~e).sum()):>5}{int(frame[s]):>9,}{W[s]:>9.1f}")


def weighted(sub):
    tp = fp = fn = tn = 0.0
    for s, (r, e) in sub.items():
        w = W[s]
        tp += w * np.sum(r & e)
        fp += w * np.sum(~r & e)
        fn += w * np.sum(r & ~e)
        tn += w * np.sum(~r & ~e)
    return {"sensitivity": tp / (tp + fn) if tp + fn else np.nan,
            "specificity": tn / (tn + fp) if tn + fp else np.nan,
            "PPV": tp / (tp + fp) if tp + fp else np.nan,
            "NPV": tn / (tn + fn) if tn + fn else np.nan}


point = weighted(base)
rng = np.random.default_rng(SEED)
idx = {s: np.arange(len(base[s][0])) for s in strata}
boot = {m: np.empty(DRAWS) for m in point}
for b in range(DRAWS):
    sub = {}
    for s in strata:
        r, e = base[s]
        pick = rng.choice(idx[s], size=len(idx[s]), replace=True)
        sub[s] = (r[pick], e[pick])
    res = weighted(sub)
    for m in boot:
        boot[m][b] = res[m]

print(f"\n  weighted to the frame; stratified bootstrap, seed {SEED}, {DRAWS:,} draws\n")
print(f"  {'metric':<16}{'estimate':>10}{'2.5%':>9}{'97.5%':>9}{'boot SE':>10}")
rows = []
for m in ("sensitivity", "specificity", "PPV", "NPV"):
    v = boot[m][~np.isnan(boot[m])]
    lo, hi = np.percentile(v, [2.5, 97.5])
    print(f"  {m:<16}{100 * point[m]:>9.2f}%{100 * lo:>8.2f}%{100 * hi:>8.2f}%"
          f"{100 * v.std(ddof=1):>9.2f}%")
    rows.append(dict(metric=m, estimate=100 * point[m], lo=100 * lo, hi=100 * hi,
                     boot_se=100 * v.std(ddof=1)))
pd.DataFrame(rows).to_csv(args.out, index=False)
print(f"\n  wrote {args.out}")
