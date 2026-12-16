#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The cells of three Supplement tables, on 114 themes (the two GLP-1 clusters of this map read as
one):

  S-1  clinical contact by stage: panel patient-years, clinical contacts and measurement days as
       median (IQR) and mean, and the share of patient-years without a clinical contact, per stage
       and over all stages; a panel patient-year without a density row counts as zero
  S-2  the cross-sectional profiles as reported and standardised, with the method of
       16_contact_density.py: by age in five bands, by sex, by both, by both in ten-year bands, and
       by the quintile band of clinical contacts; per column the distance between stage 0 and 4
       per need and per patient-year, the Spearman correlation, the themes moving materially,
       the needs per patient-year at each stage and their ratio, the themes rising and falling by
       more than half a point, the strata supported and the share of the standard left out. A
       stratum enters only with at least 1,000 patient-years at every stage. The calendar-year
       column of the table comes from 05_calendar_year.py.
  S-3  the reproductive themes among women, and thyroid needs, within age bands, from the
       per-band table of 07_composition_by_age_sex.py

Each table is written as CSV or as LaTeX data rows and printed as LaTeX rows. DuckDB runs with
48 GB and spills to $TMPDIR.

Inputs:
  --questions     the --out-questions of heard/24_final_clustering.py
  --episodes      the --out of 01_episode_stage_export.py
  --demographics  the --out of 03_demographics_export.py
  --density       the density export of 16_contact_density.py
  --reproductive  reproductive_by_band.csv of 07_composition_by_age_sex.py
Output:
  --out-dir       contact.csv, standardized.csv and supp_reproductive_rows.tex
"""
import argparse
import os
import sys
import time

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

parser = argparse.ArgumentParser(description="The cells of three Supplement tables.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--demographics", required=True, help="--out of 03_demographics_export.py")
parser.add_argument("--density", required=True, help="density export of 16_contact_density.py")
parser.add_argument("--reproductive", required=True,
                    help="reproductive_by_band.csv of 07_composition_by_age_sex.py")
parser.add_argument("--out-dir", required=True, help="directory for the three outputs")
args = parser.parse_args()

QF, ES, DEM = args.questions, args.episodes, args.demographics
DENS, REPRO, OUT_DIR = args.density, args.reproductive, args.out_dir
TMP = os.environ.get("TMPDIR", "/tmp")
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
AGE_GROUP_OF = {"u30": "u40", "30s": "u40", "40s": "40s", "50s": "50s", "60s": "60s", "70s": "70p",
                "80p": "70p"}
AGE_GROUPS = ["u40", "40s", "50s", "60s", "70p"]
AGE_LABEL = {"u40": "under 40", "40s": "40s", "50s": "50s", "60s": "60s", "70p": "70 and over"}
MIN_SUPPORT = 1000
t0 = time.time()
def step(m): print(f"\n  [{time.time()-t0:5.0f}s] {m}", flush=True)

for p in (QF, ES, DEM, DENS, REPRO):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
for s in ["SET memory_limit='48GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)

step("panel, density bands, strata")
con.execute(f"""
    CREATE TABLE st AS SELECT final_episode_id, MIN(ckm_stage) AS stage, MIN(episode_year) AS yr
    FROM read_parquet('{ES}') WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1
""")
con.execute(f"""CREATE TABLE j AS SELECT q.pat_map_id, st.yr, st.stage AS stage_ep, q.cluster
    FROM (SELECT final_episode_id, pat_map_id, cluster FROM read_parquet('{QF}')) q
    JOIN st USING (final_episode_id)""")
con.execute("CREATE TABLE panel AS SELECT pat_map_id, yr, MIN(stage_ep) AS stage FROM j GROUP BY 1, 2")
con.execute(f"""CREATE TABLE dem AS SELECT pat_map_id,
    CASE WHEN UPPER(TRIM(CAST(sex AS VARCHAR))) IN ('F','FEMALE') THEN 'F' WHEN UPPER(TRIM(CAST(sex AS VARCHAR))) IN ('M','MALE') THEN 'M' ELSE 'U' END AS sexk,
    CAST(STRFTIME(birth_date, '%Y') AS INT) AS birth_yr FROM read_parquet('{DEM}')""")
con.execute(f"""CREATE TABLE pd_ AS SELECT p.pat_map_id, p.yr, p.stage, COALESCE(d.n_clin,0) AS n_clin,
    COALESCE(d.n_meas_days,0) AS n_meas_days, (d.pat_map_id IS NULL) AS no_row
    FROM panel p LEFT JOIN read_parquet('{DENS}') d USING (pat_map_id, yr)""")
PD = con.execute("SELECT stage, n_clin, n_meas_days, no_row FROM pd_").df()
EDGES = sorted(set(float(x) for x in np.quantile(PD.n_clin, [0.2, 0.4, 0.6, 0.8])))
DB = " + ".join(f"CAST(n_clin > {e} AS INT)" for e in EDGES)
con.execute(f"CREATE TABLE pdb AS SELECT *, {DB} AS dband FROM pd_")
BAND = """CASE WHEN d.birth_yr IS NULL THEN 'NA' WHEN {yr} - d.birth_yr < 30 THEN 'u30' WHEN {yr} - d.birth_yr < 40 THEN '30s'
  WHEN {yr} - d.birth_yr < 50 THEN '40s' WHEN {yr} - d.birth_yr < 60 THEN '50s' WHEN {yr} - d.birth_yr < 70 THEN '60s'
  WHEN {yr} - d.birth_yr < 80 THEN '70s' ELSE '80p' END"""
con.execute(f"""CREATE TABLE pyk AS SELECT p.pat_map_id, p.yr, p.stage, p.dband, COALESCE(d.sexk,'U') AS sexk, {BAND.format(yr='p.yr')} AS band
    FROM pdb p LEFT JOIN dem d USING (pat_map_id)""")
con.execute("CREATE TABLE cnt_y AS SELECT pat_map_id, yr, cluster, COUNT(*) AS n FROM j WHERE cluster >= 0 GROUP BY 1,2,3")
con.execute("CREATE TABLE tot_y AS SELECT pat_map_id, yr, SUM(n) AS tn FROM cnt_y GROUP BY 1,2")
con.execute(f"""CREATE TABLE ek AS SELECT e.pat_map_id, e.yr, e.stage_ep AS stage, COALESCE(p.dband,0) AS dband,
    COALESCE(d.sexk,'U') AS sexk, {BAND.format(yr='e.yr')} AS band
    FROM (SELECT DISTINCT pat_map_id, yr, stage_ep FROM j) e LEFT JOIN pdb p USING (pat_map_id, yr) LEFT JOIN dem d USING (pat_map_id)""")
K = "stage, band, sexk, dband"
Y_py = con.execute(f"SELECT {K}, COUNT(*) AS py FROM pyk GROUP BY ALL").df()
Y_comp = con.execute("SELECT k.stage, k.band, k.sexk, k.dband, COUNT(*) AS cpy FROM pyk k JOIN tot_y t USING (pat_map_id, yr) GROUP BY ALL").df()
E_py = con.execute(f"SELECT {K}, COUNT(*) AS py FROM ek GROUP BY ALL").df()
TABLES = {}
for tag, merge in (("114", "CASE WHEN c.cluster = 15 THEN 14 ELSE c.cluster END"),):
    Yc = con.execute(f"""SELECT k.stage, k.band, k.sexk, k.dband, {merge} AS cluster, SUM(c.n) AS n, SUM(c.n * 1.0 / t.tn) AS sh
        FROM pyk k JOIN cnt_y c USING (pat_map_id, yr) JOIN tot_y t USING (pat_map_id, yr) GROUP BY ALL""").df()
    Ec = con.execute(f"""SELECT e.stage, e.band, e.sexk, e.dband, {merge.replace('c.cluster', 'j.cluster')} AS cluster, COUNT(*) AS n
        FROM j JOIN ek e ON e.pat_map_id = j.pat_map_id AND e.yr = j.yr AND e.stage = j.stage_ep WHERE j.cluster >= 0 GROUP BY ALL""").df()
    TABLES[tag] = (Yc, Ec)


def label(v, band, sexk, db):
    if v == "published": return "all"
    if v == "age": return None if band == "NA" else AGE_GROUP_OF[band]
    if v == "sex": return None if sexk == "U" else sexk
    if v == "age x sex":
        return None if band == "NA" or sexk == "U" else AGE_GROUP_OF[band] + "|" + sexk
    if v == "age x sex, 10-yr": return None if band == "NA" or sexk == "U" else band + "|" + sexk
    if v == "density": return f"d{db}"
    raise ValueError(v)


def strat(df, v):
    m = {k: label(v, *k) for k in df[["band", "sexk", "dband"]].drop_duplicates().itertuples(index=False, name=None)}
    out = df.copy(); out["k"] = [m[k] for k in zip(out.band, out.sexk, out.dband)]
    return out[out.k.notna()]


def compute(v, tag):
    Yc, Ec = TABLES[tag]
    std = v != "published"
    ypy, ycp, yc, epy, ec = (strat(x, v) for x in (Y_py, Y_comp, Yc, E_py, Ec))
    full = ypy.groupby(["stage", "k"]).py.sum().unstack(fill_value=0)
    sup = [k for k in full.columns if all(full.get(k, {}).get(s, 0) >= MIN_SUPPORT for s in STAGES)] if std else list(full.columns)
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
            "rho_need": float(spearmanr(N.Stage_0, N.Stage_4).statistic), "material": int((~flat).sum()), "n": len(t),
            "vol": vol, "ratio40": vol["Stage_4"] / vol["Stage_0"], "win": int((t.delta > 0.5).sum()), "los": int((t.delta < -0.5).sum()),
            "strata": f"{len(sup)} of {len(full.columns)}", "excl": 1 - full[sup].values.sum() / full.values.sum()}


step("S-2: the profiles as reported and standardised, on 114 themes")
COLS = ["published", "age", "sex", "age x sex", "age x sex, 10-yr", "density"]
R = {v: compute(v, "114") for v in COLS}

step("S-1: clinical contacts and measurement days")
s1 = {}
for s in STAGES + ["all"]:
    x = PD if s == "all" else PD[PD.stage == s]
    s1[s] = {k: (x[k].median(), x[k].quantile(.25), x[k].quantile(.75), x[k].mean()) for k in ("n_clin", "n_meas_days")}
    s1[s]["py"] = len(x); s1[s]["none"] = 100 * (x.n_clin == 0).mean()
step("S-3: the reproductive themes within age bands")
rb = pd.read_csv(REPRO)
print(f"  {os.path.basename(REPRO)}: {len(rb)} cells; themes {sorted(set(zip(rb.cluster, rb.sex)))}")

step("LaTeX rows")
L = ["Stage 0", "Stage 1", "Stage 2", "Stage 3", "Stage 4", "All"]
print("\n  S-1  columns: stage & patient-years & contacts median (IQR) & contacts mean & measurement days median (IQR) & days mean & no contact %")
for s, lab in zip(STAGES + ["all"], L):
    c, m = s1[s]["n_clin"], s1[s]["n_meas_days"]
    print(f"  {lab} & {s1[s]['py']:,} & {c[0]:.0f} ({c[1]:.0f}--{c[2]:.0f}) & {c[3]:.2f} & "
          f"{m[0]:.0f} ({m[1]:.0f}--{m[2]:.0f}) & {m[3]:.2f} & {s1[s]['none']:.1f} \\\\")
print(f"  (panel patient-years without any encounter or measurement: {int(PD.no_row.sum()):,}; counted as zero)")
print("\n  S-2  columns: row & as reported & age & sex & age x sex & age x sex, 10-yr & "
      "clinical contact")
rows2 = [("Distance 0 vs 4, per need (pp)", lambda x: f"{x['tvd_need']:.1f}"),
         ("Distance 0 vs 4, per patient-year (pp)", lambda x: f"{x['tvd_py']:.1f}"),
         ("Spearman 0 vs 4", lambda x: f"{x['rho_need']:.2f}"),
         ("Themes moving materially (of 114)", lambda x: f"{x['material']}")]
rows2 += [(f"Needs per patient-year, {s.replace('_', ' ')}", (lambda s_: lambda x: f"{x['vol'][s_]:.2f}")(s)) for s in STAGES]
rows2 += [("Volume ratio, Stage 4 / Stage 0", lambda x: f"{x['ratio40']:.2f}"),
          ("Themes rising > 0.5 pp", lambda x: f"{x['win']}"), ("Themes falling > 0.5 pp", lambda x: f"{x['los']}"),
          ("Strata supported", lambda x: x["strata"]), ("Standard excluded, %", lambda x: f"{100 * x['excl']:.2f}")]
for lab, f in rows2:
    print(f"  {lab.replace('%', chr(92) + '%')} & " + " & ".join(f(R[v]) for v in COLS) + " \\\\")
S2 = pd.DataFrame({v: [f(R[v]) for lab, f in rows2] for v in COLS}, index=[lab for lab, f in rows2])
S2.rename_axis("row").to_csv(f"{OUT_DIR}/standardized.csv")
pd.DataFrame({s: {"patient_years": s1[s]["py"], "contacts_median": s1[s]["n_clin"][0],
                  "contacts_q1": s1[s]["n_clin"][1], "contacts_q3": s1[s]["n_clin"][2],
                  "contacts_mean": s1[s]["n_clin"][3], "days_median": s1[s]["n_meas_days"][0],
                  "days_q1": s1[s]["n_meas_days"][1], "days_q3": s1[s]["n_meas_days"][2],
                  "days_mean": s1[s]["n_meas_days"][3], "no_contact_pct": s1[s]["none"]}
              for s in STAGES + ["all"]}).T.rename_axis("stage").to_csv(f"{OUT_DIR}/contact.csv")
print("\n  S-3  columns: theme & sex & band & patient-years at 0 / 4 & share % at Stage 0..4 & "
      "rate per patient-year at Stage 0..4   (a dagger marks fewer than 1,000 patient-years)")
rows4 = []
for (cl, sx), g in rb.groupby(["cluster", "sex"], sort=False):
    for b in AGE_GROUPS:
        x = g[g.age_group == b].set_index("stage").reindex(STAGES)
        dag = lambda i: "\\textsuperscript{\\textdagger}" if bool(x.thin.iloc[i]) else ""
        sh = " & ".join(f"{x.share.iloc[i]:.2f}{dag(i)}" for i in range(5))
        rt = " & ".join(f"{x.rate.iloc[i]:.4f}{dag(i)}" for i in range(5))
        rows4.append(f"{cl} & {sx} & {AGE_LABEL[b]} & {int(x.py.iloc[0]):,} / "
                     f"{int(x.py.iloc[4]):,} & {sh} & {rt} \\\\")
for r_ in rows4:
    print("  " + r_)
open(f"{OUT_DIR}/supp_reproductive_rows.tex", "w").write("\n".join(rows4) + "\n")
print(f"\n  wrote contact.csv, standardized.csv, supp_reproductive_rows.tex to {OUT_DIR}"
      f"   [{time.time()-t0:.0f}s]")
