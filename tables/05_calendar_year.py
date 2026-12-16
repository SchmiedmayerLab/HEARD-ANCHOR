#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The calendar-year column of the Supplement table of standardised profiles.

The cross-sectional profiles, on 114 themes (the two GLP-1 clusters of this map read as one),
standardised by direct standardisation to the distribution of calendar years across all panel
patient-years, with the method and the rows of 04_supplement_cells.py; a year enters the
standard only with at least 1,000 patient-years at every stage. The profile as reported is
computed beside it as the reference.

Inputs:
  --questions     the --out-questions of heard/24_final_clustering.py
  --episodes      the --out of 01_episode_stage_export.py
  --demographics  the --out of 03_demographics_export.py
Output:
  --out           CSV, the rows of the table for the two columns
"""
import argparse
import os
import sys
import time

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

parser = argparse.ArgumentParser(
    description="The calendar-year column of the standardised profiles.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--demographics", required=True, help="--out of 03_demographics_export.py")
parser.add_argument("--out", required=True, help="output CSV, the rows of the table")
args = parser.parse_args()

QF, ES, DEM, OUT = args.questions, args.episodes, args.demographics, args.out
TMP = os.environ.get("TMPDIR", "/tmp")
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
MIN_SUPPORT = 1000
t0 = time.time()
def step(m): print(f"\n  [{time.time()-t0:5.0f}s] {m}", flush=True)
for p in (QF, ES, DEM):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
for s in ["SET memory_limit='80GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)

step("tables: panel, strata by stage x age band x sex x calendar year")
con.execute(f"""CREATE TABLE st AS
    SELECT final_episode_id, MIN(ckm_stage) AS stage, MIN(episode_year) AS yr
    FROM read_parquet('{ES}') WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1""")
con.execute(f"""CREATE TABLE j AS
    SELECT q.pat_map_id, st.yr, st.stage AS stage_ep,
           CASE WHEN q.cluster = 15 THEN 14 ELSE q.cluster END AS cluster
    FROM (SELECT final_episode_id, pat_map_id, cluster FROM read_parquet('{QF}')) q
    JOIN st USING (final_episode_id)""")
con.execute("CREATE TABLE panel AS SELECT pat_map_id, yr, MIN(stage_ep) AS stage FROM j GROUP BY 1, 2")
con.execute(f"""CREATE TABLE dem AS SELECT pat_map_id,
    CASE WHEN UPPER(TRIM(CAST(sex AS VARCHAR))) IN ('F','FEMALE') THEN 'F' WHEN UPPER(TRIM(CAST(sex AS VARCHAR))) IN ('M','MALE') THEN 'M' ELSE 'U' END AS sexk,
    CAST(STRFTIME(birth_date, '%Y') AS INT) AS birth_yr FROM read_parquet('{DEM}')""")
BAND = """CASE WHEN d.birth_yr IS NULL THEN 'NA' WHEN {yr} - d.birth_yr < 30 THEN 'u30' WHEN {yr} - d.birth_yr < 40 THEN '30s'
  WHEN {yr} - d.birth_yr < 50 THEN '40s' WHEN {yr} - d.birth_yr < 60 THEN '50s' WHEN {yr} - d.birth_yr < 70 THEN '60s'
  WHEN {yr} - d.birth_yr < 80 THEN '70s' ELSE '80p' END"""
con.execute(f"""CREATE TABLE pyk AS SELECT p.pat_map_id, p.yr, p.stage, COALESCE(d.sexk,'U') AS sexk, {BAND.format(yr='p.yr')} AS band
    FROM panel p LEFT JOIN dem d USING (pat_map_id)""")
con.execute("CREATE TABLE cnt_y AS SELECT pat_map_id, yr, cluster, COUNT(*) AS n FROM j WHERE cluster >= 0 GROUP BY 1,2,3")
con.execute("CREATE TABLE tot_y AS SELECT pat_map_id, yr, SUM(n) AS tn FROM cnt_y GROUP BY 1,2")
con.execute(f"""CREATE TABLE ek AS SELECT e.pat_map_id, e.yr, e.stage_ep AS stage, COALESCE(d.sexk,'U') AS sexk, {BAND.format(yr='e.yr')} AS band
    FROM (SELECT DISTINCT pat_map_id, yr, stage_ep FROM j) e LEFT JOIN dem d USING (pat_map_id)""")
K = "stage, band, sexk, yr"
Y_py = con.execute(f"SELECT {K}, COUNT(*) AS py FROM pyk GROUP BY ALL").df()
Y_comp = con.execute("SELECT k.stage, k.band, k.sexk, k.yr, COUNT(*) AS cpy FROM pyk k JOIN tot_y t USING (pat_map_id, yr) GROUP BY ALL").df()
Y_c = con.execute("""SELECT k.stage, k.band, k.sexk, k.yr, c.cluster, SUM(c.n) AS n, SUM(c.n * 1.0 / t.tn) AS sh
    FROM pyk k JOIN cnt_y c USING (pat_map_id, yr) JOIN tot_y t USING (pat_map_id, yr) GROUP BY ALL""").df()
E_py = con.execute(f"SELECT {K}, COUNT(*) AS py FROM ek GROUP BY ALL").df()
E_c = con.execute("""SELECT e.stage, e.band, e.sexk, e.yr, j.cluster, COUNT(*) AS n
    FROM j JOIN ek e ON e.pat_map_id = j.pat_map_id AND e.yr = j.yr AND e.stage = j.stage_ep WHERE j.cluster >= 0 GROUP BY ALL""").df()


def label(v, band, sexk, yr):
    if v == "published": return "all"
    if v == "calendar year": return str(yr)
    raise ValueError(v)


def strat(df, v):
    m = {k: label(v, *k) for k in df[["band", "sexk", "yr"]].drop_duplicates().itertuples(index=False, name=None)}
    out = df.copy(); out["k"] = [m[k] for k in zip(out.band, out.sexk, out.yr)]
    return out[out.k.notna()]


def compute(v):
    std = v != "published"
    ypy, ycp, yc, epy, ec = (strat(x, v) for x in (Y_py, Y_comp, Y_c, E_py, E_c))
    full = ypy.groupby(["stage", "k"]).py.sum().unstack(fill_value=0).reindex(STAGES, fill_value=0)
    sup = [k for k in full.columns if all(full[k].get(s, 0) >= MIN_SUPPORT for s in STAGES)] if std else list(full.columns)
    W = full[sup].sum(axis=0); W = W / W.sum()
    sel = lambda d: d[d.k.isin(sup)]
    ypy, ycp, yc, epy, ec = map(sel, (ypy, ycp, yc, epy, ec))
    g = lambda d, c, x: d.groupby(c)[x].sum()
    Ypy, Ycp = g(ypy, ["stage", "k"], "py"), g(ycp, ["stage", "k"], "cpy")
    Yn, Ysh = g(yc, ["stage", "k", "cluster"], "n"), g(yc, ["stage", "k", "cluster"], "sh")
    Epy, En = g(epy, ["stage", "k"], "py"), g(ec, ["stage", "k", "cluster"], "n")
    need, pyp, vol = {}, {}, {}
    for s in STAGES:
        if std:
            r_ = En.loc[s] / Epy.loc[s].reindex(En.loc[s].index.get_level_values(0)).values
            num = (r_ * W.reindex(r_.index.get_level_values(0)).values).groupby(level=1).sum()
            need[s] = num / num.sum()
            m = Ysh.loc[s] / Ycp.loc[s].reindex(Ysh.loc[s].index.get_level_values(0)).values
            pyp[s] = (m * W.reindex(m.index.get_level_values(0)).values).groupby(level=1).sum()
            rn = Yn.loc[s].groupby(level=0).sum() / Ypy.loc[s]
            vol[s] = float((rn * W.reindex(rn.index)).sum())
        else:
            e_ = En.loc[s].groupby(level=1).sum(); need[s] = e_ / e_.sum()
            pyp[s] = Ysh.loc[s].groupby(level=1).sum() / Ycp.loc[s].sum()
            vol[s] = float(Yn.loc[s].sum() / Ypy.loc[s].sum())
    N, P = pd.DataFrame(need).fillna(0), pd.DataFrame(pyp).fillna(0)
    t = (100 * N).round(3)
    t["delta"] = (t.Stage_4 - t.Stage_0).round(3)
    t["ratio"] = (t.Stage_4 / t.Stage_0).round(3).replace([np.inf, -np.inf], np.nan)
    flat = (t.delta.abs() < 0.5) & (t.ratio > 0.8) & (t.ratio < 1.25)
    tv = lambda a, b: 50 * float(np.abs(a - b).sum())
    return {"tvd_need": tv(N.Stage_0, N.Stage_4), "tvd_py": tv(P.Stage_0, P.Stage_4),
            "rho_need": float(spearmanr(N.Stage_0, N.Stage_4).statistic), "material": int((~flat).sum()),
            "vol": vol, "ratio40": vol["Stage_4"] / vol["Stage_0"], "win": t[t.delta > 0.5].sort_values("delta", ascending=False),
            "los": t[t.delta < -0.5].sort_values("delta"), "strata": f"{len(sup)} of {len(full.columns)}",
            "excl": 1 - full[sup].values.sum() / full.values.sum(), "table": t, "py": full.sum(axis=1)}


step("the profile as reported, and standardised to one calendar-year distribution")
COLS = ["published", "calendar year"]
R = {v: compute(v) for v in COLS}
rows2 = [("Distance 0 vs 4, per need (pp)", lambda x: f"{x['tvd_need']:.1f}"),
         ("Distance 0 vs 4, per patient-year (pp)", lambda x: f"{x['tvd_py']:.1f}"),
         ("Spearman 0 vs 4", lambda x: f"{x['rho_need']:.2f}"),
         ("Themes moving materially (of 114)", lambda x: f"{x['material']}")]
for s in STAGES:
    rows2.append((f"Needs per patient-year, {s.replace('_', ' ')}",
                  (lambda s_: lambda x: f"{x['vol'][s_]:.2f}")(s)))
rows2 += [("Volume ratio, Stage 4 / Stage 0", lambda x: f"{x['ratio40']:.2f}"),
          ("Themes rising > 0.5 pp", lambda x: f"{len(x['win'])}"),
          ("Themes falling > 0.5 pp", lambda x: f"{len(x['los'])}"),
          ("Strata supported", lambda x: x["strata"]), ("Standard excluded, %", lambda x: f"{100 * x['excl']:.2f}")]
print(f"\n  {'':<40}" + "".join(f"{c:>16}" for c in COLS))
for lab, f in rows2:
    print(f"  {lab:<40}" + "".join(f"{f(R[c]):>16}" for c in COLS))
pd.DataFrame({v: [f(R[v]) for lab, f in rows2] for v in COLS}, index=[lab for lab, f in rows2]) \
    .rename_axis("row").to_csv(OUT)
print(f"\n  wrote {OUT}   [{time.time()-t0:.0f}s]")
