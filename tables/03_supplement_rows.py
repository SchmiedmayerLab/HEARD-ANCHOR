#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The rows of the four Supplement tables on the clusters, as LaTeX data rows:

  supp_clusters_rows.tex            all clusters by family: number, name, clinically or
                                    function-defined, CKM relevance, alternative class, needs,
                                    share overall and per stage; one header row per family
  supp_relevance_themes_rows.tex    the core and possible themes with family, needs and their share
                                    at stage 0 and stage 4
  supp_relevance_readings_rows.tex  the five readings of the CKM share per stage
  supp_signals_rows.tex             the naming signals per cluster: family, alternative family,
                                    dominant category and its share, clinically or function-defined,
                                    the top keywords, the example needs (withheld) and the reason
                                    for the family

The keywords of three clusters are kept to an allow-list, because their keywords are names;
clinician names are withheld. Every row is data only, LaTeX-safe, with no comment line. Family
names are printed as the paper writes them. The CKM relevance is the rule of 17_ckm_relevance.py.

Inputs:
  --families  the manual family assignment (heard/examples/cluster_families.csv shows the format)
  --evidence  the --out-csv of heard/27_cluster_evidence.py
  --table     the --out of 17_ckm_relevance.py
  --readings  the --out-readings of 17_ckm_relevance.py
Output:
  --out-dir   the four row files
"""
import argparse
import os
import sys

import pandas as pd

parser = argparse.ArgumentParser(description="The rows of the Supplement tables on the clusters.")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--evidence", required=True, help="--out-csv of heard/27_cluster_evidence.py")
parser.add_argument("--table", required=True, help="--out of 17_ckm_relevance.py")
parser.add_argument("--readings", required=True, help="--out-readings of 17_ckm_relevance.py")
parser.add_argument("--out-dir", required=True, help="directory for the four row files")
args = parser.parse_args()

FAM, EVD, A65, READ, OUT_DIR = args.families, args.evidence, args.table, args.readings, args.out_dir
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
CORE = [14, 17, 20, 21, 28, 31, 36, 42, 47, 50, 54, 55]
POSSIBLE = [11, 22, 29, 30, 35, 53, 88, 90, 92, 93, 95, 96, 101]
CONTESTED = {17: "possible", 28: "possible", 29: "none", 30: "none", 92: "none", 96: "none",
             **{c: "possible" for c in (2, 4, 8, 9, 18, 40, 41, 49, 73, 83, 85, 86, 89)}}
KEEP_ONLY = {91: set(), 104: {"referrals", "referral"}, 92: {"cvs", "rite", "caremark", "aid", "specialty"}}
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
for p in (FAM, EVD, A65, READ):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
fam = pd.read_csv(FAM)
evd = pd.read_csv(EVD)
a65 = pd.read_csv(A65)
readings = pd.read_csv(READ, index_col=0)
fam_of = dict(zip(fam.cluster, fam.family))
name_of = dict(zip(fam.cluster, fam.name))
alt_of = dict(zip(fam.cluster, fam.family_alt))
basis_of = dict(zip(fam.cluster, fam.decision_basis))
if set(evd.cluster) != set(fam.cluster) or set(a65.cluster) != set(fam.cluster):
    sys.exit("ABORT: the evidence, the table and the family file do not cover the same clusters.")
needs = a65[["cluster", "needs"]].merge(fam[["cluster", "family"]], on="cluster")
TOTAL = int(needs.needs.sum())
ft = needs.groupby("family").agg(clusters=("cluster", "size"), needs=("needs", "sum")).sort_values("needs", ascending=False)
ft["share"] = 100 * ft.needs / TOTAL
defined = evd.set_index("cluster").borderline.eq("YES").map({True: "clinical", False: "function"})
rel = {c: "core" for c in CORE} | {c: "possible" for c in POSSIBLE}
a65i = a65.set_index("cluster")

rows = []
for f_, x in ft.iterrows():
    n_th = int(x.clusters) - (1 if f_ == fam_of[14] else 0)
    word = "theme" if n_th == 1 else "themes"
    rows.append(f"\\multicolumn{{12}}{{l}}{{\\textbf{{{tex(pretty(f_))}}} ({n_th} {word}, "
                f"{int(x.needs):,} needs, {x.share:.1f}\\%)}} \\\\")
    for c in a65i[a65i.index.map(fam_of) == f_].sort_values("needs", ascending=False).index:
        th = 14 if c == 15 else c
        note = {14: " (read with cluster 15 as one theme)",
                15: " (read with cluster 14 as one theme)"}
        nm = tex(a65i.loc[c, "name"]) + note.get(c, "")
        row = a65i.loc[c]
        contested = CONTESTED.get(th, "")
        stages = " & ".join(f"{row[f'share_{s[-1]}']:.2f}" for s in STAGES)
        rows.append(f"{c} & {nm} & {defined[c]} & {rel.get(th, 'none')} & {contested} & "
                    f"{int(row.needs):,} & {row.share:.2f} & {stages} \\\\")
open(f"{OUT_DIR}/supp_clusters_rows.tex", "w").write("\n".join(rows) + "\n")

rows = []
t114 = (a65.assign(theme=a65.cluster.replace({15: 14})).groupby("theme")
        .agg(needs=("needs", "sum"), s0=("share_0", "sum"), s4=("share_4", "sum")))
for lab, ids in (("core", CORE), ("possible", POSSIBLE)):
    rows.append(f"\\multicolumn{{5}}{{l}}{{\\textbf{{CKM relevance: {lab}}}}} \\\\")
    for c in sorted(ids, key=lambda c: -t114.loc[c, "needs"]):
        rows.append(f"{tex(name_of[c])} & {tex(pretty(fam_of[c]))} & "
                    f"{int(t114.loc[c, 'needs']):,} & {t114.loc[c, 's0']:.2f} & "
                    f"{t114.loc[c, 's4']:.2f} \\\\")
open(f"{OUT_DIR}/supp_relevance_themes_rows.tex", "w").write("\n".join(rows) + "\n")

rows = [f"{lab} & " + " & ".join(f"{x:.2f}" for x in v) + " \\\\" for lab, v in readings.iterrows()]
open(f"{OUT_DIR}/supp_relevance_readings_rows.tex", "w").write("\n".join(rows) + "\n")

rows = []
for r in evd.sort_values("cluster").itertuples():
    toks = str(r.keywords).split()
    if r.cluster in KEEP_ONLY:
        toks = [x for x in toks if x in KEEP_ONLY[r.cluster]]
    kw = " ".join(toks) if toks else "(clinician names; withheld)"
    alt = alt_of[r.cluster] if isinstance(alt_of[r.cluster], str) else ""
    rows.append(f"{r.cluster} & {tex(name_of[r.cluster])} & {tex(pretty(fam_of[r.cluster]))} & "
                f"{tex(pretty(alt))} & {tex(r.top_category.replace('_', ' '))} & "
                f"{r.top_category_pct:.1f} & "
                f"{defined[r.cluster]} & {tex(kw)} & withheld & {tex(basis_of[r.cluster])} \\\\")
open(f"{OUT_DIR}/supp_signals_rows.tex", "w").write("\n".join(rows) + "\n")
print(f"wrote the four row files to {OUT_DIR}")
