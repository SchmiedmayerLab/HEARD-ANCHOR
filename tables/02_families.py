#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The family table: for every family, its clusters, its clustered needs and their share of all
clustered needs, ordered by size.

The needs per cluster are those of the table of 17_ckm_relevance.py, each need at its episode's
stage; the family of each cluster comes from the family file. Family names are printed as the
paper writes them. The table is printed, written as CSV and printed as LaTeX rows.

Inputs:
  --families  the manual family assignment (heard/examples/cluster_families.csv shows the format)
  --table     the --out of 17_ckm_relevance.py
Output:
  --out       CSV, one row per family
"""
import argparse
import os
import sys

import pandas as pd

parser = argparse.ArgumentParser(description="The family table.")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--table", required=True, help="--out of 17_ckm_relevance.py")
parser.add_argument("--out", required=True, help="output CSV, one row per family")
args = parser.parse_args()

FAM, A65, OUT = args.families, args.table, args.out
PRETTY = {"SYMPTOMS and conditions": "Symptoms and conditions", "ACCESS to care": "Access to care",
          "DIAGNOSTICS laboratory": "Diagnostics, laboratory", "MEDICATION therapy": "Medication therapy",
          "DIAGNOSTICS imaging": "Diagnostics, imaging", "ADMINISTRATION and coverage": "Administration and coverage",
          "MONITORING, DEVICES and self-management": "Monitoring, devices and self-management",
          "SCREENING and prevention": "Screening and prevention", "MEDICATION supply": "Medication supply",
          "PROCEDURES and interventions": "Procedures and interventions",
          "REPRODUCTIVE and sexual health": "Reproductive and sexual health",
          "TREATMENT planning and urgent concerns": "Treatment planning and urgent concerns", "COVID-19": "COVID-19"}
pretty = lambda f: PRETTY.get(f, f)
def tex(s):
    return str(s).replace("\\", "").replace("&", r"\&").replace("%", r"\%").replace("_", " ").replace("#", r"\#")
for p in (FAM, A65):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
fam = pd.read_csv(FAM)
a65 = pd.read_csv(A65)
needs = a65[["cluster", "needs"]].merge(fam[["cluster", "family"]], on="cluster")
if len(needs) != len(a65):
    sys.exit(f"ABORT: {len(a65) - len(needs)} clusters of the table have no family.")
TOTAL = int(needs.needs.sum())
ft = needs.groupby("family").agg(clusters=("cluster", "size"), needs=("needs", "sum")).sort_values("needs", ascending=False)
ft["share"] = 100 * ft.needs / TOTAL
print(f"  clustered needs {TOTAL:,}")
print(f"  {'rank':>4}  {'family':<44}{'clusters':>9}{'needs':>12}{'share':>8}")
for i, (f_, x) in enumerate(ft.iterrows(), 1):
    print(f"  {i:>4}  {f_:<44}{int(x.clusters):>9}{int(x.needs):>12,}{x.share:>7.1f}%")
ft.round(4).to_csv(OUT)
print("\n  LaTeX rows: family & clusters & needs & share \\\\")
for f_, x in ft.iterrows():
    print(f"  {tex(pretty(f_))} & {int(x.clusters)} & {int(x.needs):,} & {x.share:.1f} \\\\")
print(f"\n  wrote {OUT}")
