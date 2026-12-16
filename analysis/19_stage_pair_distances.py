#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The distance between stage profiles for every pair of stages, counted per need and per
patient-year, for the whole cohort and for the patients whose clustered needs fall in two or
more stages. All on 114 themes, the two GLP-1 clusters of this map read as one.

Per need, a stage's profile is each theme's share of the stage's clustered needs, as in
05_themes_114.py. Per patient-year, it is the per patient-year shares summed per stage and
divided by the stage's patient-years, as in 04_stage_composition.py.

PART 1  The whole cohort. The total variation distance for all ten stage pairs in both
        countings, and for the pairs one, two, three and four stages apart their median and
        their mean.
PART 2  The patients in two or more stages. Their own profiles in both countings: the distance
        between stage 0 and stage 4, the Spearman correlation between the two profiles, the
        number of themes moving materially (a theme is flat when its share changes by less than
        0.5 percentage points and its ratio lies between 0.8 and 1.25, shares in percent to
        three decimals), the support per stage, and the ten pairs.

DuckDB runs with 48 GB and spills to $TMPDIR.

Inputs:
  --questions  the --out-questions of heard/24_final_clustering.py
  --episodes   the --out of 01_episode_stage_export.py
Output:
  --out        CSV, one row per stage pair: stages apart and the four distances in
               percentage points
"""
import argparse
import itertools
import os
import sys
import time

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

parser = argparse.ArgumentParser(
    description="The distance between stage profiles for every pair of stages.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--out", required=True, help="output CSV, one row per stage pair")
args = parser.parse_args()

QF, ES, OUT = args.questions, args.episodes, args.out
TMP = os.environ.get("TMPDIR", "/tmp")
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
PAIRS = list(itertools.combinations(STAGES, 2))
KEY = "CASE WHEN cluster = 15 THEN 14 ELSE cluster END"          # the two GLP-1 clusters as one
MOVERS = "WHERE pat_map_id IN (SELECT pat_map_id FROM multi)"
t0 = time.time()
for p in (QF, ES):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
for s in ["SET memory_limit='48GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)
print("=" * 90)
print("the distance between stage profiles, every stage pair, per need and per patient-year")
print("=" * 90)

# ---- the tables: per need (nd) and per patient-year (comp) ------------------------------------
con.execute(f"""CREATE TABLE st AS
    SELECT final_episode_id, MIN(ckm_stage) AS stage, MIN(episode_year) AS yr
    FROM read_parquet('{ES}') WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1""")
con.execute(f"""CREATE TABLE nd AS SELECT q.pat_map_id, st.stage, {KEY} AS k
    FROM (SELECT final_episode_id, pat_map_id, cluster FROM read_parquet('{QF}')
          WHERE cluster >= 0) q
    JOIN st USING (final_episode_id)""")
con.execute(f"""CREATE TABLE j AS SELECT q.pat_map_id, st.yr, st.stage, q.cluster
    FROM (SELECT final_episode_id, pat_map_id, cluster FROM read_parquet('{QF}')) q
    JOIN st USING (final_episode_id)""")
con.execute("CREATE TABLE panel AS SELECT pat_map_id, yr, MIN(stage) AS stage FROM j GROUP BY 1, 2")
con.execute(f"CREATE TABLE cnt AS SELECT pat_map_id, yr, {KEY} AS k, COUNT(*) AS n FROM j WHERE cluster >= 0 GROUP BY 1, 2, 3")
con.execute("CREATE TABLE tot AS SELECT pat_map_id, yr, SUM(n) AS n FROM cnt GROUP BY 1, 2")
con.execute("""CREATE TABLE comp AS SELECT p.pat_map_id, p.yr, p.stage, c.k, c.n * 1.0 / t.n AS share
    FROM panel p JOIN cnt c ON c.pat_map_id = p.pat_map_id AND c.yr = p.yr JOIN tot t ON t.pat_map_id = p.pat_map_id AND t.yr = p.yr""")
con.execute("CREATE TABLE multi AS SELECT pat_map_id FROM (SELECT pat_map_id, COUNT(DISTINCT stage) AS m FROM comp GROUP BY 1) WHERE m >= 2")
n_multi = con.execute("SELECT COUNT(*) FROM multi").fetchone()[0]
print(f"  tables built [{time.time() - t0:.0f}s]", flush=True)


def need_profile(where=""):
    d = con.execute(f"SELECT stage, k, COUNT(*) AS n FROM nd {where} GROUP BY 1, 2").df()
    c = d.pivot(index="k", columns="stage", values="n").reindex(columns=STAGES).fillna(0)
    return c / c.sum(), c.sum()


def py_profile(where=""):
    den = con.execute(f"SELECT stage, COUNT(DISTINCT (pat_map_id, yr)) AS n_py FROM comp {where} GROUP BY 1").df()
    dd = con.execute(f"SELECT stage, k, SUM(share) AS s FROM comp {where} GROUP BY 1, 2").df().merge(den, on="stage")
    dd["share"] = dd.s / dd.n_py
    return dd.pivot(index="k", columns="stage", values="share").reindex(columns=STAGES).fillna(0), den.set_index("stage").n_py


def tvd(a, b):
    return 0.5 * float(np.abs(a - b).sum())


def rho(a, b):
    return float(spearmanr(a, b).statistic)


def material(N):
    """Shares in percent to three decimals; flat = |delta| < 0.5 pp and 0.8 < ratio < 1.25."""
    t = (100 * N).round(3)
    delta = (t["Stage_4"] - t["Stage_0"]).round(3)
    ratio = (t["Stage_4"] / t["Stage_0"]).round(3).replace([np.inf, -np.inf], np.nan)
    flat = (delta.abs() < 0.5) & (ratio > 0.8) & (ratio < 1.25)
    return int((~flat).sum()), len(t)


def pairs(P):
    return [tvd(P[a], P[b]) for a, b in PAIRS]


def gradient(vals):
    out = {}
    for gap in (1, 2, 3, 4):
        v = [x for (a, b), x in zip(PAIRS, vals) if STAGES.index(b) - STAGES.index(a) == gap]
        out[gap] = (float(np.median(v)), float(np.mean(v)), len(v))
    return out


# ============================================================ PART 1: the whole cohort
print(f"\n  [{time.time() - t0:5.0f}s] PART 1: the whole cohort, 114 themes", flush=True)
N_all, n_need_all = need_profile()
P_all, n_py_all = py_profile()
need_all, py_all = pairs(N_all), pairs(P_all)

print("\n  every stage pair, whole cohort (pp)")
print(f"  {'pair':<8}{'per need':>10}{'per patient-year':>18}")
for (a, b), x, y in zip(PAIRS, need_all, py_all):
    print(f"  {a[-1]}-{b[-1]:<6}{100 * x:>10.2f}{100 * y:>18.2f}")
print("\n  by stages apart (pp): median over the pairs | mean | pairs")
print(f"  {'apart':<8}{'need, median':>14}{'need, mean':>12}{'py, median':>12}{'py, mean':>10}{'pairs':>7}")
gn, gp = gradient(need_all), gradient(py_all)
for gap in (1, 2, 3, 4):
    print(f"  {gap:<8}{100 * gn[gap][0]:>14.2f}{100 * gn[gap][1]:>12.2f}{100 * gp[gap][0]:>12.2f}"
          f"{100 * gp[gap][1]:>10.2f}{gn[gap][2]:>7}")

# ============================================================ PART 2: two or more stages
print(f"\n  [{time.time() - t0:5.0f}s] PART 2: the {n_multi:,} patients whose clustered needs fall "
      f"in two or more stages", flush=True)
N_m, n_need_m = need_profile(MOVERS)
P_m, n_py_m = py_profile(MOVERS)
need_m, py_m = pairs(N_m), pairs(P_m)
mat_m, n_th = material(N_m)
print(f"  {'':<38}{'whole cohort':>14}{'two or more':>14}")
rows = [("per need, Stage 0 vs 4 (pp)",
         100 * tvd(N_all.Stage_0, N_all.Stage_4), 100 * tvd(N_m.Stage_0, N_m.Stage_4), "{:.2f}"),
        ("per patient-year, Stage 0 vs 4 (pp)",
         100 * tvd(P_all.Stage_0, P_all.Stage_4), 100 * tvd(P_m.Stage_0, P_m.Stage_4), "{:.2f}"),
        ("Spearman 0 vs 4, per need",
         rho(N_all.Stage_0, N_all.Stage_4), rho(N_m.Stage_0, N_m.Stage_4), "{:.3f}"),
        ("Spearman 0 vs 4, per patient-year",
         rho(P_all.Stage_0, P_all.Stage_4), rho(P_m.Stage_0, P_m.Stage_4), "{:.3f}"),
        ("themes moving materially", material(N_all)[0], mat_m, "{:.0f}")]
for lab, a, b, f in rows:
    print(f"  {lab:<38}{f.format(a):>14}{f.format(b):>14}")
print(f"  {'themes':<38}{len(N_all):>14}{n_th:>14}")
print("\n  support by stage: needs | patient-years with a clustered need")
print(f"  {'stage':<10}{'needs, all':>14}{'needs, two+':>16}{'py, all':>12}{'py, two+':>14}")
for s in STAGES:
    print(f"  {s:<10}{int(n_need_all[s]):>14,}{int(n_need_m.get(s, 0)):>16,}"
          f"{int(n_py_all[s]):>12,}{int(n_py_m.get(s, 0)):>14,}")
print("\n  every stage pair, the patients in two or more stages (pp)")
print(f"  {'pair':<8}{'per need':>10}{'per patient-year':>18}")
for (a, b), x, y in zip(PAIRS, need_m, py_m):
    print(f"  {a[-1]}-{b[-1]:<6}{100 * x:>10.2f}{100 * y:>18.2f}")
gm, gq = gradient(need_m), gradient(py_m)
print("\n  by stages apart, the patients in two or more stages (pp): median | mean")
print(f"  {'apart':<8}{'need, median':>14}{'need, mean':>12}{'py, median':>12}{'py, mean':>10}")
for gap in (1, 2, 3, 4):
    print(f"  {gap:<8}{100 * gm[gap][0]:>14.2f}{100 * gm[gap][1]:>12.2f}{100 * gq[gap][0]:>12.2f}"
          f"{100 * gq[gap][1]:>10.2f}")

out = pd.DataFrame({"pair": [f"{a[-1]}-{b[-1]}" for a, b in PAIRS],
                    "apart": [STAGES.index(b) - STAGES.index(a) for a, b in PAIRS],
                    "need_all_pp": [100 * x for x in need_all],
                    "py_all_pp": [100 * x for x in py_all],
                    "need_movers_pp": [100 * x for x in need_m], "py_movers_pp": [100 * x for x in py_m]})
out.to_csv(OUT, index=False, float_format="%.4f")
print(f"\n  wrote {OUT} ({len(out)} rows)   done [{time.time() - t0:.0f}s]")
