#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The five logistical themes per patient-year, and the largest changes of share between stage 0 and
stage 4.

PART 1  The five logistical themes per patient-year: appointment scheduling and availability,
        medication and pharmacy, pharmacy routing, phone contact and messaging, test results and
        their release. As in 06_volume_by_stage.py, an episode's stage is the lowest of its rows,
        a patient-year is a patient and a calendar year with at least one need, its stage the
        lowest stage of its episodes, and the denominator is every patient-year of the stage.
        Reported: all clustered needs per patient-year, the needs of the five themes per
        patient-year at each stage, together and each alone, the factor from stage 0 to stage 4,
        and the five themes' share counted two ways, per need at the episode's stage and among
        the needs of the stage's patient-years.

PART 2  The largest changes of share between stage 0 and stage 4, on 114 themes, per need at the
        episode's stage, as in 05_themes_114.py. A theme moves materially unless its share, in
        percent to three decimals, changes by less than 0.5 percentage points and its ratio lies
        between 0.8 and 1.25. Reported: the themes moving materially, the themes gaining and
        losing more than 0.5 points with their summed shares, the rank of blood-pressure
        monitoring, the five largest gains and falls in percentage points and, among the themes
        moving materially, the five largest and smallest factors (from the unrounded shares),
        each with its CKM relevance as in 17_ckm_relevance.py. The column "pp exact" is the
        difference of the unrounded shares, rounded once to two decimals.

Clusters are addressed by their numbers on this study's map and checked against the names in the
family file. DuckDB runs with 48 GB and spills to $TMPDIR.

Inputs:
  --questions  the --out-questions of heard/24_final_clustering.py
  --episodes   the --out of 01_episode_stage_export.py
  --families   the manual family assignment (heard/examples/cluster_families.csv shows the format)
Output:
  --out        CSV, one row per theme: counts and shares per stage, change, factor, whether it
               moves materially, and its CKM relevance
"""
import argparse
import os
import sys
import time

import duckdb
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(
    description="The five logistical themes per patient-year, and the largest changes of share.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--out", required=True, help="output CSV, one row per theme")
args = parser.parse_args()

QF, ES, FAM, OUTCSV = args.questions, args.episodes, args.families, args.out
TMP = os.environ.get("TMPDIR", "/tmp")
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
LOGI = {99: "Appointment scheduling and availability", 95: "Medication and pharmacy", 92: "Pharmacy routing",
        106: "Phone contact and messaging", 88: "Test results and their release"}
CORE = [14, 17, 20, 21, 28, 31, 36, 42, 47, 50, 54, 55]         # theme 14 = clusters 14 + 15
POSSIBLE = [11, 22, 29, 30, 35, 53, 88, 90, 92, 93, 95, 96, 101]
GLP_NAME = "GLP-1 receptor agonists"
BP = "Blood-pressure monitoring"
t0 = time.time()


def step(m):
    print(f"\n  [{time.time() - t0:5.0f}s] {m}", flush=True)


def same(lab, a, b):
    if a != b:
        sys.exit(f"ABORT: {lab}: {a} against {b}.")
    print(f"  {lab}: {a:,.0f}   ok", flush=True)


for p in (QF, ES, FAM):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
for s in ["SET memory_limit='48GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)
fam = pd.read_csv(FAM)[["cluster", "name"]]
for c, n in LOGI.items():
    if fam.loc[fam.cluster == c, "name"].tolist() != [n]:
        sys.exit(f"ABORT: cluster {c} is not '{n}' in the name file.")
print("=" * 100)
print("the five logistical themes per patient-year; the largest changes of share, stage 0 to 4")
print("=" * 100)

# ---- the tables, as 06_volume_by_stage.py builds them -------------------------------------------
step("the tables")
con.execute(f"""
    CREATE TABLE st AS
    SELECT final_episode_id, MIN(ckm_stage) AS ckm_stage,
           MIN(episode_year) AS episode_year
    FROM read_parquet('{ES}')
    WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1
""")
con.execute(f"""
    CREATE TABLE j AS
    SELECT q.pat_map_id, st.episode_year AS yr, st.ckm_stage AS stage, q.cluster
    FROM (SELECT final_episode_id, pat_map_id, cluster
          FROM read_parquet('{QF}')) q
    JOIN st USING (final_episode_id)
""")
con.execute("CREATE TABLE panel AS SELECT pat_map_id, yr, MIN(stage) AS stage FROM j GROUP BY 1,2")
ids = ", ".join(str(c) for c in LOGI)
con.execute(f"""CREATE TABLE cnt AS SELECT pat_map_id, yr, COUNT(*) AS n,
                       COUNT(*) FILTER (WHERE cluster IN ({ids})) AS n5,
                       {", ".join(f"COUNT(*) FILTER (WHERE cluster = {c}) AS n_{c}" for c in LOGI)}
                FROM j WHERE cluster >= 0 GROUP BY 1,2""")

# ======================================================================================== PART 1
step("PART 1: needs per patient-year, all clustered needs and the five logistical themes")
d = con.execute(f"""
    SELECT p.stage, COUNT(*) AS py_all, COALESCE(SUM(c.n), 0) AS needs, COALESCE(SUM(c.n5), 0) AS needs5,
           {", ".join(f"COALESCE(SUM(c.n_{c}), 0) AS n_{c}" for c in LOGI)}
    FROM panel p LEFT JOIN cnt c ON c.pat_map_id = p.pat_map_id AND c.yr = p.yr
    GROUP BY 1 ORDER BY 1
""").df().set_index("stage").reindex(STAGES).astype("int64")
d["rate"] = d.needs / d.py_all
same("the five themes' needs add up from the single themes",
     float(d.needs5.sum()), float(sum(d[f"n_{c}"].sum() for c in LOGI)))
d["rate5"] = d.needs5 / d.py_all
d["share5_py"] = 100 * d.needs5 / d.needs
print(f"\n  {'stage':<10}{'patient-years':>15}{'needs':>13}{'per py':>9}{'needs, five themes':>21}{'per py':>9}{'share %':>10}")
for s in STAGES:
    r = d.loc[s]
    print(f"  {s:<10}{int(r.py_all):>15,}{int(r.needs):>13,}{r.rate:>9.3f}{int(r.needs5):>21,}{r.rate5:>9.4f}{r.share5_py:>10.2f}")
f_all, f5 = d.rate["Stage_4"] / d.rate["Stage_0"], d.rate5["Stage_4"] / d.rate5["Stage_0"]
print("\n  the five logistical themes together, needs per patient-year: "
      + " / ".join(f"{d.rate5[s]:.3f}" for s in STAGES))
print(f"  factor stage 0 to stage 4: five themes {f5:.3f}  |  all clustered needs {f_all:.3f}  |  "
      f"five themes' rise is {100 * (f5 - 1) / (f_all - 1):.1f} % of the total's rise; ratio of the factors {f5 / f_all:.3f}")
print(f"  increase stage 0 to 4, needs per patient-year: five themes {d.rate5['Stage_4'] - d.rate5['Stage_0']:.3f} "
      f"of {d.rate['Stage_4'] - d.rate['Stage_0']:.3f}")
print(f"\n  each theme, needs per patient-year at stages 0-4, and its factor 0 to 4")
for c, n in LOGI.items():
    r = d[f"n_{c}"] / d.py_all
    print(f"    {n:<44}" + "  ".join(f"{r[s]:.4f}" for s in STAGES) + f"   x{r['Stage_4'] / r['Stage_0']:.2f}")

# the same five themes' share per need at the episode's stage
pn = con.execute("SELECT stage, cluster, COUNT(*) AS n FROM j WHERE cluster >= 0 GROUP BY 1, 2").df()
tot = pn.groupby("stage").n.sum().reindex(STAGES)
five = pn[pn.cluster.isin(list(LOGI))].groupby("stage").n.sum().reindex(STAGES)
print("\n  the five themes' share, per need at the episode's stage against among the needs of the "
      "stage's patient-years")
for s in STAGES:
    print(f"      {s}: per need {100 * five[s] / tot[s]:.2f} %   |   by patient-year {d.share5_py[s]:.2f} %   "
          f"|   needs at the episode's stage {int(tot[s]):,}, in the stage's patient-years {int(d.needs[s]):,}")
same("both counts hold the same needs", float(tot.sum()), float(d.needs.sum()))

# ======================================================================================== PART 2
step("PART 2: the 114-theme table per need at the episode's stage, and the largest changes")
m = pn.copy()
m["cluster"] = m.cluster.replace({15: 14})
m = m.groupby(["stage", "cluster"], as_index=False).n.sum()
f = fam[fam.cluster != 15].copy()
f.loc[f.cluster == 14, "name"] = GLP_NAME
m = m.merge(f, on="cluster")
cs = m.pivot_table(index="cluster", columns="stage", values="n", aggfunc="sum").fillna(0).reindex(columns=STAGES)
exact = 100 * cs / cs.sum()
t = exact.round(3)
t["delta"] = (t.Stage_4 - t.Stage_0).round(3)
t["ratio"] = (t.Stage_4 / t.Stage_0).round(3).replace([np.inf, -np.inf], np.nan)
name = f.set_index("cluster")["name"]
flat = (t.delta.abs() < 0.5) & (t.ratio > 0.8) & (t.ratio < 1.25)
t["material"] = ~flat
win, los = t[t.delta > 0.5], t[t.delta < -0.5]
bp = name[name == BP].index[0]
r0 = int(exact.Stage_0.rank(ascending=False, method="min")[bp])
r4 = int(exact.Stage_4.rank(ascending=False, method="min")[bp])
print(f"  themes {len(t)}; moving materially {int(t.material.sum())}")
for lab, g in (("gaining", win), ("losing", los)):
    print(f"  themes {lab} more than 0.5 pp: {len(g)}; their share at stage 0 "
          f"{exact.loc[g.index, 'Stage_0'].sum():.1f} %, at stage 4 "
          f"{exact.loc[g.index, 'Stage_4'].sum():.1f} %")
print(f"  blood-pressure monitoring: rank {r0} at stage 0, rank {r4} at stage 4, of {len(t)}")
rel = {c: "core" for c in CORE} | {c: "possible" for c in POSSIBLE}
t["relevance"] = [rel.get(c, "none") for c in t.index]
t["name"] = t.index.map(name)
t["factor"] = exact.Stage_4 / exact.Stage_0
t["delta_exact"] = exact.Stage_4 - exact.Stage_0


def show(df, title):
    print(f"\n  {title}")
    print(f"    {'theme':<46}{'stage 0 %':>10}{'stage 4 %':>10}{'pp':>8}{'pp exact':>10}{'factor':>9}{'1/factor':>10}   relevance")
    for c, r in df.iterrows():
        print(f"    {r['name'][:45]:<46}{r.Stage_0:>10.3f}{r.Stage_4:>10.3f}{r.delta:>+8.3f}{r.delta_exact:>+10.2f}{r.factor:>9.3f}{1 / r.factor:>10.2f}   {r.relevance}")


M = t[t.material]
show(t.sort_values("delta_exact").head(5), "the five largest falls, percentage points (all 114 themes)")
show(t.sort_values("delta_exact", ascending=False).head(5), "the five largest gains, percentage points (all 114 themes)")
show(M.sort_values("factor", ascending=False).head(5),
     "among the themes moving materially: the five largest relative gains "
     "(factor stage 4 over stage 0, unrounded shares)")
show(M.sort_values("factor").head(5),
     "among the themes moving materially: the five largest relative falls")
print("\n  among the themes moving materially, by relevance: " + ", ".join(f"{k} {v}" for k, v in M.relevance.value_counts().items())
      + f"   |   rising {int((M.factor > 1).sum())}, falling {int((M.factor < 1).sum())}")
print(f"  the smallest stage-0 share among the five largest relative gains: {M.sort_values('factor', ascending=False).head(5).Stage_0.min():.3f} % "
      f"({int(cs.loc[M.sort_values('factor', ascending=False).index[0], 'Stage_0'])} needs at stage 0 for the first)")
out = t[["name", "relevance", "Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4", "delta", "factor", "material"]].copy()
for s in STAGES:
    out[f"n_{s}"] = cs[s].astype(int)
out.sort_values("delta").to_csv(OUTCSV)
print(f"\n  wrote {OUTCSV}: {len(out)} themes   [{time.time() - t0:.0f}s]\n\n  done")
