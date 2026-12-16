#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
How much of the cross-sectional stage differences is the age and sex of the stage populations?

Stage 0 is young and mostly female, stage 4 old and mostly male. The script measures how much of
the difference between the stage profiles is that composition, by direct standardisation, and
keeps each quantity on its own definition:
  per need          each need counts once, assigned to the stage of its episode (distance,
                    Spearman, material change, rising and falling themes)
  per patient-year  mean over patient-years of each year's own shares, the year assigned to its
                    lowest stage (distance, split-half floor)
  volume            clustered needs per panel patient-year, same year stage, denominator the whole
                    panel including years whose needs are all noise

DIRECT STANDARDISATION IS THE SAME FORMULA WITH DIFFERENT WEIGHTS. For each stage s and stratum k:
  per need          sum_k W_k R(s,k,c) / sum_k W_k R(s,k)   with R = needs per patient-year
  per patient-year  sum_k W_k M(s,k,c)                      with M = mean share in the stratum
  volume            sum_k W_k R(s,k)
With W equal to the stage's own distribution these return the unstandardised values exactly; with
W the age-by-sex distribution of all panel patient-years they return the standardised ones.

SUPPORT. A stratum enters the standard only if every stage has at least 1,000 panel patient-years
in it. Nothing is extrapolated; the excluded share is printed. Each variant (age, sex, age x sex,
age x sex in ten-year bands) is shown three ways - unstandardised, restricted to its supported
strata with the stage's own weights, and standardised - so the pure standardisation effect is the
step from the second to the third.

The unstandardised values and the demographics of the panel patient-years are printed first on
the 115 clusters of the map; everything after runs on 114 themes, the two GLP-1 clusters (14 and
15) merged. A second calculation follows the reproductive themes among women within age bands,
share of needs and rate per patient-year, and thyroid for both sexes.

DuckDB runs with 48 GB and spills to $TMPDIR.

Inputs:
  --questions     the --out-questions of heard/24_final_clustering.py
  --episodes      the --out of 01_episode_stage_export.py
  --demographics  the --out of 03_demographics_export.py
  --families      the manual family assignment (heard/examples/cluster_families.csv shows the
                  format)
Output:
  --out-dir       variants_summary.csv, winners_losers.csv, support.csv, reproductive_by_band.csv,
                  reproductive_summary.csv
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
    description="Age and sex behind the cross-sectional stage profiles.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--demographics", required=True, help="--out of 03_demographics_export.py")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--out-dir", required=True, help="directory for the five result tables")
args = parser.parse_args()

QF = args.questions
ES = args.episodes
DEM = args.demographics
FAM = args.families
OUT_DIR = args.out_dir
TMP = os.environ.get("TMPDIR", "/tmp")
SEED_HALF = 20260824
MIN_SUPPORT = 1000
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
A8_OF = {"u30": "u40", "30s": "u40", "40s": "40s", "50s": "50s", "60s": "60s",
         "70s": "70p", "80p": "70p"}
A8 = ["u40", "40s", "50s", "60s", "70p"]
GLP_MERGE = {15: 14}
REPRO_CLUSTERS = {23: "Fertility", 65: "Contraception", 61: "Mammography",
                  64: "Hormones and menopause", 4: "Thyroid"}

t0 = time.time()
def step(m): print(f"\n  [{time.time()-t0:5.0f}s] {m}", flush=True)

for p in (QF, ES, DEM, FAM):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")

con = duckdb.connect()
for s in ["SET memory_limit='48GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)

print("=" * 96)
print("age and sex behind the cross-sectional stage profiles")
print("=" * 96)

# ------------------------------------------------------------------ the data, once
step("step 1/7: episodes, patient-years, demographics")
con.execute(f"""
    CREATE TABLE st AS
    SELECT final_episode_id, MIN(ckm_stage) AS stage, MIN(episode_year) AS yr
    FROM read_parquet('{ES}')
    WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1
""")
con.execute(f"""
    CREATE TABLE j AS
    SELECT q.pat_map_id, st.yr, st.stage AS stage_ep, q.cluster
    FROM (SELECT final_episode_id, pat_map_id, cluster FROM read_parquet('{QF}')) q
    JOIN st USING (final_episode_id)
""")
con.execute("CREATE TABLE panel AS SELECT pat_map_id, yr, MIN(stage_ep) AS stage FROM j GROUP BY 1, 2")

raw_sex = con.execute(f"SELECT sex, COUNT(*) AS n FROM read_parquet('{DEM}') GROUP BY 1 ORDER BY 2 DESC").df()
print("  sex values in the demographics file:", dict(zip(raw_sex.sex.astype(str), raw_sex.n)))
con.execute(f"""
    CREATE TABLE dem AS
    SELECT pat_map_id,
           CASE WHEN UPPER(TRIM(CAST(sex AS VARCHAR))) IN ('F','FEMALE') THEN 'F'
                WHEN UPPER(TRIM(CAST(sex AS VARCHAR))) IN ('M','MALE')   THEN 'M'
                ELSE 'U' END AS sexk,
           CAST(STRFTIME(birth_date, '%Y') AS INT) AS birth_yr
    FROM read_parquet('{DEM}')
""")
BAND = """CASE WHEN d.birth_yr IS NULL THEN 'NA'
               WHEN {yr} - d.birth_yr < 30 THEN 'u30' WHEN {yr} - d.birth_yr < 40 THEN '30s'
               WHEN {yr} - d.birth_yr < 50 THEN '40s' WHEN {yr} - d.birth_yr < 60 THEN '50s'
               WHEN {yr} - d.birth_yr < 70 THEN '60s' WHEN {yr} - d.birth_yr < 80 THEN '70s'
               ELSE '80p' END"""
HALF = f"CASE WHEN ABS(HASH({{p}}.pat_map_id || '|{SEED_HALF}')) % 2 = 0 THEN 'A' ELSE 'B' END"
con.execute(f"""
    CREATE TABLE pyk AS
    SELECT p.pat_map_id, p.yr, p.stage, COALESCE(d.sexk, 'U') AS sexk,
           p.yr - d.birth_yr AS age, {BAND.format(yr='p.yr')} AS band, {HALF.format(p='p')} AS half
    FROM panel p LEFT JOIN dem d USING (pat_map_id)
""")
con.execute("CREATE TABLE cnt_y AS SELECT pat_map_id, yr, cluster, COUNT(*) AS n FROM j WHERE cluster >= 0 GROUP BY 1,2,3")
con.execute("CREATE TABLE tot_y AS SELECT pat_map_id, yr, SUM(n) AS tn FROM cnt_y GROUP BY 1,2")

step("step 2/7: aggregates by stage, age band, sex and half")
K = "stage, band, sexk, half"
Y_py = con.execute(f"SELECT {K}, COUNT(*) AS py FROM pyk GROUP BY ALL").df()
Y_comp = con.execute(f"""SELECT k.stage, k.band, k.sexk, k.half, COUNT(*) AS cpy
                         FROM pyk k JOIN tot_y t USING (pat_map_id, yr) GROUP BY ALL""").df()
Y_c = con.execute(f"""
    SELECT k.stage, k.band, k.sexk, k.half, c.cluster, SUM(c.n) AS n, SUM(c.n * 1.0 / t.tn) AS sh
    FROM pyk k JOIN cnt_y c USING (pat_map_id, yr) JOIN tot_y t USING (pat_map_id, yr)
    GROUP BY ALL
""").df()
con.execute(f"""
    CREATE TABLE ek AS
    SELECT e.pat_map_id, e.yr, e.stage_ep AS stage, COALESCE(d.sexk, 'U') AS sexk,
           {BAND.format(yr='e.yr')} AS band, {HALF.format(p='e')} AS half
    FROM (SELECT DISTINCT pat_map_id, yr, stage_ep FROM j) e LEFT JOIN dem d USING (pat_map_id)
""")
E_py = con.execute(f"SELECT {K}, COUNT(*) AS py FROM ek GROUP BY ALL").df()
E_c = con.execute(f"""
    SELECT j.stage_ep AS stage, {BAND.format(yr='j.yr')} AS band, COALESCE(d.sexk, 'U') AS sexk,
           {HALF.format(p='j')} AS half, j.cluster, COUNT(*) AS n
    FROM j LEFT JOIN dem d USING (pat_map_id) WHERE j.cluster >= 0 GROUP BY ALL
""").df()
demo = con.execute("""
    SELECT stage, COUNT(*) AS py, MEDIAN(age) AS med_age,
           AVG(CASE WHEN sexk='F' THEN 1.0 WHEN sexk='M' THEN 0.0 END) AS fem,
           SUM(CASE WHEN sexk='U' THEN 1 ELSE 0 END) AS unk_sex,
           SUM(CASE WHEN age IS NULL THEN 1 ELSE 0 END) AS unk_age
    FROM pyk GROUP BY 1 ORDER BY 1
""").df()
fam = pd.read_csv(FAM)
NAME = dict(zip(fam.cluster, fam.name))


def merge_glp(df):
    df = df.copy()
    df["cluster"] = df.cluster.replace(GLP_MERGE)
    keys = [c for c in df.columns if c not in ("n", "sh")]
    return df.groupby(keys, as_index=False)[[c for c in ("n", "sh") if c in df.columns]].sum()


def label(variant, band, sexk):
    if variant == "published":
        return "all"
    if variant == "age":
        return None if band == "NA" else A8_OF[band]
    if variant == "sex":
        return None if sexk == "U" else sexk
    if variant == "age x sex":
        return None if band == "NA" or sexk == "U" else A8_OF[band] + "|" + sexk
    if variant == "age x sex, 10-yr":
        return None if band == "NA" or sexk == "U" else band + "|" + sexk
    raise ValueError(variant)


def strat(df, variant):
    m = {(b, s): label(variant, b, s) for b, s in df[["band", "sexk"]].drop_duplicates().itertuples(index=False)}
    out = df.copy()
    out["k"] = [m[(b, s)] for b, s in zip(out.band, out.sexk)]
    return out[out.k.notna()]


def compute(variant, Yc, Ec, standardise, half=None, restrict=True):
    """Profiles and volume for one variant. half=None pools both halves."""
    ypy, ycomp, ypc, epy, epc = Y_py, Y_comp, Yc, E_py, Ec
    if half is not None:
        ypy, ycomp, ypc, epy, epc = (x[x.half == half] for x in (ypy, ycomp, ypc, epy, epc))
    ypy_s, ycomp_s, ypc_s = strat(ypy, variant), strat(ycomp, variant), strat(ypc, variant)
    epy_s, epc_s = strat(epy, variant), strat(epc, variant)
    full = strat(Y_py, variant).groupby(["stage", "k"]).py.sum().unstack(fill_value=0)
    supported = [k for k in full.columns if all(full.get(k, {}).get(s, 0) >= MIN_SUPPORT for s in STAGES)] \
        if restrict and variant != "published" else list(full.columns)
    W = full[supported].sum(axis=0)
    W = W / W.sum()
    sel = lambda d: d[d.k.isin(supported)]
    ypy_s, ycomp_s, ypc_s, epy_s, epc_s = map(sel, (ypy_s, ycomp_s, ypc_s, epy_s, epc_s))
    g = lambda d, cols, v: d.groupby(cols)[v].sum()
    Ypy, Ycp = g(ypy_s, ["stage", "k"], "py"), g(ycomp_s, ["stage", "k"], "cpy")
    Yn, Ysh = g(ypc_s, ["stage", "k", "cluster"], "n"), g(ypc_s, ["stage", "k", "cluster"], "sh")
    Epy, En = g(epy_s, ["stage", "k"], "py"), g(epc_s, ["stage", "k", "cluster"], "n")
    need, pyp, vol = {}, {}, {}
    for s in STAGES:
        if standardise:
            r = (En.loc[s] / Epy.loc[s].reindex(En.loc[s].index.get_level_values(0)).values)
            num = (r * W.reindex(r.index.get_level_values(0)).values).groupby(level=1).sum()
            need[s] = num / num.sum()
            m = (Ysh.loc[s] / Ycp.loc[s].reindex(Ysh.loc[s].index.get_level_values(0)).values)
            pyp[s] = (m * W.reindex(m.index.get_level_values(0)).values).groupby(level=1).sum()
            rn = Yn.loc[s].groupby(level=0).sum() / Ypy.loc[s]
            vol[s] = float((rn * W.reindex(rn.index)).sum())
        else:
            e = En.loc[s].groupby(level=1).sum()
            need[s] = e / e.sum()
            pyp[s] = Ysh.loc[s].groupby(level=1).sum() / Ycp.loc[s].sum()
            vol[s] = float(Yn.loc[s].sum() / Ypy.loc[s].sum())
    N = pd.DataFrame(need).fillna(0.0)
    P = pd.DataFrame(pyp).fillna(0.0)
    excl = 1 - full[supported].values.sum() / full.values.sum()
    excl_by = {s: 1 - full.loc[s, supported].sum() / full.loc[s].sum() for s in STAGES}
    return {"need": N, "py": P, "vol": vol, "W": W, "supported": supported,
            "all_strata": list(full.columns), "full": full, "excl": excl, "excl_by": excl_by}


def tvd(a, b):
    a, b = a.align(b, fill_value=0)
    return 0.5 * float(np.abs(a - b).sum())


def rho(a, b):
    a, b = a.align(b, fill_value=0)
    return float(spearmanr(a, b).statistic)


def pct_table(N):
    """Per-need shares in percent rounded to three decimals, as cluster_by_stage_pct.csv holds them."""
    t = (100 * N).round(3)
    t["delta"] = (t["Stage_4"] - t["Stage_0"]).round(3)
    t["ratio"] = (t["Stage_4"] / t["Stage_0"]).round(3).replace([np.inf, -np.inf], np.nan)
    return t


def metrics(res):
    N, P, v = res["need"], res["py"], res["vol"]
    t = pct_table(N)
    flat = (t.delta.abs() < 0.5) & (t.ratio > 0.8) & (t.ratio < 1.25)
    win, los = t[t.delta > 0.5], t[t.delta < -0.5]
    return {"tvd_need": 100 * tvd(N.Stage_0, N.Stage_4), "rho_need": rho(N.Stage_0, N.Stage_4),
            "tvd_py": 100 * tvd(P.Stage_0, P.Stage_4), "rho_py": rho(P.Stage_0, P.Stage_4),
            "material": int((~flat).sum()), "n_clusters": len(t),
            "n_win": len(win), "win0": win.Stage_0.sum(), "win4": win.Stage_4.sum(),
            "n_los": len(los), "los0": los.Stage_0.sum(), "los4": los.Stage_4.sum(),
            "vol": v, "vol_ratio": v["Stage_4"] / v["Stage_0"], "table": t}


def split_half(variant, Yc, Ec, standardise):
    full = compute(variant, Yc, Ec, standardise)
    A = compute(variant, Yc, Ec, standardise, half="A")
    B = compute(variant, Yc, Ec, standardise, half="B")
    floor = {s: tvd(A["py"][s], B["py"][s]) for s in STAGES}
    pairs = {(x, y): tvd(full["py"][x], full["py"][y]) for x, y in itertools.combinations(STAGES, 2)}
    cons = {k: d / max(floor[k[0]], floor[k[1]]) for k, d in pairs.items()}
    rh = {s: rho(A["py"][s], B["py"][s]) for s in STAGES}
    return {"floor": floor, "pairs": pairs, "cons": cons, "rho_half": rh,
            "med_floor": float(np.median(list(floor.values()))),
            "med_pair": float(np.median(list(pairs.values()))),
            "ratio_med": float(np.median(list(pairs.values())) / np.median(list(floor.values()))),
            "ratio_04_f4": pairs[("Stage_0", "Stage_4")] / floor["Stage_4"]}


# ------------------------------------------------------------------ unstandardised, 115 clusters
step("step 3/7: the published values, 115 clusters, unstandardised")
pan = int(Y_py.py.sum())
pub = compute("published", Y_c, E_c, standardise=False)
M = metrics(pub)
SH = split_half("published", Y_c, E_c, standardise=False)
values = [
    ("panel patient-years", pan, 0),
    ("TVD 0 vs 4, per need (pp)", M["tvd_need"], 1),
    ("Spearman 0 vs 4, per need", M["rho_need"], 1),
    ("TVD 0 vs 4, per patient-year (pp)", M["tvd_py"], 1),
    ("Spearman 0 vs 4, per patient-year", M["rho_py"], 1),
    ("clusters with material change", M["material"], 0),
    ("winners (> +0.5 pp)", M["n_win"], 0),
    ("winners' share at 0 (%)", M["win0"], 1),
    ("winners' share at 4 (%)", M["win4"], 1),
    ("losers (< -0.5 pp)", M["n_los"], 0),
    ("losers' share at 0 (%)", M["los0"], 1),
    ("losers' share at 4 (%)", M["los4"], 1),
    ("volume, Stage 0", M["vol"]["Stage_0"], 1),
    ("volume, Stage 4", M["vol"]["Stage_4"], 1),
    ("volume ratio 0 to 4", M["vol_ratio"], 1),
    ("split-half floor, median", SH["med_floor"], 1),
    ("distance between stages, median", SH["med_pair"], 1),
]
print(f"  {'quantity':<38}{'value':>14}")
for lab, got, dec in values:
    g = f"{got:,.0f}" if dec == 0 else f"{got:.4f}"
    print(f"  {lab:<38}{g:>14}")
print(f"\n  informational: split-half rho by stage "
      + ", ".join(f"{s[-1]} {v:.3f}" for s, v in SH["rho_half"].items())
      + f" | extreme 0 vs 4 over the Stage-4 floor {SH['ratio_04_f4']:.1f}")
print(f"\n  demographics of the panel patient-years (lowest stage of the year):")
print(f"  {'stage':<9}{'patient-years':>15}{'median age':>12}{'% female':>10}{'sex unknown':>13}{'age unknown':>13}")
for r in demo.itertuples():
    print(f"  {r.stage:<9}{r.py:>15,}{r.med_age:>12.1f}{100*r.fem:>9.1f}%{r.unk_sex:>13,}{r.unk_age:>13,}")
print("\n  continuing with the two GLP-1 clusters merged")

# ------------------------------------------------------------------ the merged baseline
Yc = merge_glp(Y_c)
Ec = merge_glp(E_c)
NAME[14] = "GLP-1 (both clusters)"

step("step 4/7: support of the strata")
VARIANTS = ["age", "sex", "age x sex", "age x sex, 10-yr"]
supp_rows = []
for v in VARIANTS:
    r = compute(v, Yc, Ec, standardise=True)
    full = r["full"]
    print(f"\n  {v}: {len(r['supported'])} of {len(r['all_strata'])} strata supported "
          f"(every stage >= {MIN_SUPPORT:,} patient-years); excluded share of the standard "
          f"{100*r['excl']:.2f}%")
    print("    excluded share by stage: " + ", ".join(f"{s[-1]} {100*x:.2f}%" for s, x in r["excl_by"].items()))
    for k in r["all_strata"]:
        if k not in r["supported"]:
            cells = ", ".join(f"{s[-1]} {int(full.loc[s, k]):,}" for s in STAGES)
            print(f"    NOT SUPPORTED  {k:<10} patient-years by stage: {cells}")
    for k in r["all_strata"]:
        for s in STAGES:
            supp_rows.append({"variant": v, "stratum": k, "stage": s, "py": int(full.loc[s, k]),
                              "supported": k in r["supported"]})
pd.DataFrame(supp_rows).to_csv(f"{OUT_DIR}/support.csv", index=False)

# ------------------------------------------------------------------ the variants
step("step 5/7: published, restricted and standardised, per variant")
base = compute("published", Yc, Ec, standardise=False)
MB, SHB = metrics(base), split_half("published", Yc, Ec, standardise=False)
rows = [{"variant": "published (114, GLP-1 merged)", "how": "-", **{k: v for k, v in MB.items() if k != "table"},
         **{k: v for k, v in SHB.items() if k.startswith(("med", "ratio"))}}]
RES = {}
for v in VARIANTS:
    for how, std in (("restricted, own weights", False), ("standardised", True)):
        r = compute(v, Yc, Ec, standardise=std)
        m, sh = metrics(r), split_half(v, Yc, Ec, standardise=std)
        cons = sorted(sh["cons"].values())
        rows.append({"variant": v, "how": how, **{k: val for k, val in m.items() if k != "table"},
                     **{k: val for k, val in sh.items() if k.startswith(("med", "ratio"))},
                     "cons_min": cons[0], "cons_med": float(np.median(cons)), "cons_max": cons[-1]})
        RES[(v, how)] = (m, sh)
cb = sorted(split_half("published", Yc, Ec, standardise=False)["cons"].values())
rows[0].update({"cons_min": cb[0], "cons_med": float(np.median(cb)), "cons_max": cb[-1]})
S = pd.DataFrame(rows)
S["vol0"] = [x["Stage_0"] for x in S.vol]
S["vol1"] = [x["Stage_1"] for x in S.vol]
S["vol3"] = [x["Stage_3"] for x in S.vol]
S["vol4"] = [x["Stage_4"] for x in S.vol]
print(f"\n  a) distances Stage 0 vs 4   b) material change   d) volume per patient-year")
print(f"  {'variant':<22}{'how':<25}{'TVD need':>9}{'rho need':>9}{'TVD py':>8}{'rho py':>8}"
      f"{'material':>10}{'vol 0':>7}{'vol 1':>7}{'vol 3':>7}{'vol 4':>7}{'4/0':>6}")
for r in S.itertuples():
    print(f"  {r.variant[:21]:<22}{r.how[:24]:<25}{r.tvd_need:>9.2f}{r.rho_need:>9.3f}{r.tvd_py:>8.2f}"
          f"{r.rho_py:>8.3f}{r.material:>5}/{r.n_clusters:<4}{r.vol0:>7.2f}{r.vol1:>7.2f}{r.vol3:>7.2f}"
          f"{r.vol4:>7.2f}{r.vol_ratio:>6.2f}")
print(f"\n  e) between stages against the split-half floor (per patient-year profiles)")
print(f"  {'variant':<22}{'how':<25}{'floor med':>10}{'pair med':>10}{'med/med':>9}{'0v4/fl4':>9}"
      f"{'pair/max floor: min':>21}{'med':>7}{'max':>7}")
for r in S.itertuples():
    print(f"  {r.variant[:21]:<22}{r.how[:24]:<25}{r.med_floor:>10.4f}{r.med_pair:>10.4f}{r.ratio_med:>9.1f}"
          f"{r.ratio_04_f4:>9.1f}{r.cons_min:>21.1f}{r.cons_med:>7.1f}{r.cons_max:>7.1f}")
S.drop(columns=["vol"]).to_csv(f"{OUT_DIR}/variants_summary.csv", index=False)

# ------------------------------------------------------------------ winners and losers
step("step 6/7: winners and losers, published against age x sex standardised")
tb = MB["table"]
ts = RES[("age x sex", "standardised")][0]["table"]
tr = RES[("age x sex", "restricted, own weights")][0]["table"]
wl = pd.DataFrame({"name": [NAME.get(c, str(c)) for c in tb.index],
                   "d_pub": tb.delta.values}, index=tb.index)
wl["d_restr"] = tr.delta.reindex(wl.index)
wl["d_std"] = ts.delta.reindex(wl.index)
for side, cond_b, cond_s, title in (("win", wl.d_pub > 0.5, wl.d_std > 0.5, "WINNERS (> +0.5 pp)"),
                                    ("los", wl.d_pub < -0.5, wl.d_std < -0.5, "LOSERS (< -0.5 pp)")):
    sub = wl[cond_b | cond_s].sort_values("d_pub", ascending=(side == "los"))
    print(f"\n  {title}: published {int(cond_b.sum())}, standardised {int(cond_s.sum())}")
    print(f"  {'cluster':<44}{'published':>11}{'restricted':>12}{'standardised':>14}   status")
    for c, r in sub.iterrows():
        st_ = ("stays" if cond_b[c] and cond_s[c] else "DROPS OUT" if cond_b[c] else "COMES IN")
        print(f"  {r['name'][:43]:<44}{r.d_pub:>+11.2f}{r.d_restr:>+12.2f}{r.d_std:>+14.2f}   {st_}")
wl.to_csv(f"{OUT_DIR}/winners_losers.csv")

# ------------------------------------------------------------------ calculation 2
step("step 7/7: the reproductive themes among women, within five age bands")
yc = Yc.copy()
yc["age_group"] = yc.band.map(A8_OF)
ypy = Y_py.copy()
ypy["age_group"] = ypy.band.map(A8_OF)


def band_table(cl, sex):
    py = ypy[ypy.sexk == sex].groupby(["age_group", "stage"]).py.sum()
    tot = yc[yc.sexk == sex].groupby(["age_group", "stage"]).n.sum()
    nc = yc[(yc.sexk == sex) & (yc.cluster == cl)].groupby(["age_group", "stage"]).n.sum()
    t = pd.DataFrame({"py": py, "needs": tot, "n": nc}).fillna(0).reset_index()
    t = t[t.age_group.isin(A8)]
    t["share"] = 100 * t.n / t.needs
    t["rate"] = t.n / t.py
    t["thin"] = t.py < MIN_SUPPORT
    return t


out2, summ = [], []
for cl, short in REPRO_CLUSTERS.items():
    for sex in (("F", "M") if cl == 4 else ("F",)):
        t = band_table(cl, sex)
        t["cluster"], t["sex"] = short, sex
        out2.append(t)
        print(f"\n  {short} - {'women' if sex == 'F' else 'men'}   (* fewer than {MIN_SUPPORT:,} patient-years: shown, not read)")
        print(f"  {'band':<6}{'py at 0':>10}{'py at 4':>10}   share of needs % at 0 1 2 3 4"
              f"{'':>6}rate per patient-year at 0 1 2 3 4")
        for b in A8:
            tb_ = t[t.age_group == b].set_index("stage").reindex(STAGES)
            sh = " ".join(f"{x:5.2f}{'*' if th else ' '}" for x, th in zip(tb_.share, tb_.thin))
            rt = " ".join(f"{x:6.4f}{'*' if th else ' '}" for x, th in zip(tb_.rate, tb_.thin))
            print(f"  {b:<6}{int(tb_.py.iloc[0]):>10,}{int(tb_.py.iloc[-1]):>10,}   {sh}   {rt}")
        ok = [b for b in A8
              if all(t[(t.age_group == b) & (t.stage == s)].py.sum() >= MIN_SUPPORT
                     for s in ("Stage_0", "Stage_4"))]
        W = t[t.age_group.isin(ok)].groupby("age_group").py.sum()
        W = W / W.sum()
        def std(s, what):
            x = t[(t.stage == s) & (t.age_group.isin(ok))].set_index("age_group")
            if what == "rate":
                return float((W * x.rate.reindex(W.index)).sum())
            return 100 * float((W * (x.n / x.py).reindex(W.index)).sum() /
                               (W * (x.needs / x.py).reindex(W.index)).sum())
        s0, s4, r0, r4 = std("Stage_0", "share"), std("Stage_4", "share"), std("Stage_0", "rate"), std("Stage_4", "rate")
        g = t[t.age_group.isin(ok)].pivot(index="age_group", columns="stage",
                                           values=["share", "rate"])
        dsh = int((g["share"]["Stage_4"] < g["share"]["Stage_0"]).sum())
        drt = int((g["rate"]["Stage_4"] < g["rate"]["Stage_0"]).sum())
        def verdict(a, b, nd, m):
            if b < a and nd == m: return "decline in every band"
            if b < a: return f"decline overall, {nd} of {m} bands"
            if nd == 0: return "no decline in any band"
            return f"no decline overall, {nd} of {m} bands"
        summ.append({"cluster": short, "sex": sex, "bands": len(ok), "share0": s0, "share4": s4,
                     "rate0": r0, "rate4": r4, "bands_share_down": dsh, "bands_rate_down": drt,
                     "share_verdict": verdict(s0, s4, dsh, len(ok)),
                     "rate_verdict": verdict(r0, r4, drt, len(ok))})
pd.concat(out2).to_csv(f"{OUT_DIR}/reproductive_by_band.csv", index=False)
SU = pd.DataFrame(summ)
SU.to_csv(f"{OUT_DIR}/reproductive_summary.csv", index=False)
print(f"\n  SUMMARY - Stage 0 against Stage 4, standardised to the sex's own age distribution over the"
      f" bands supported at both stages")
print(f"  {'cluster':<24}{'sex':<5}{'bands':>6}{'share 0':>9}{'share 4':>9}{'rate 0':>9}{'rate 4':>9}"
      f"   share                          rate")
for r in SU.itertuples():
    print(f"  {r.cluster:<24}{r.sex:<5}{r.bands:>6}{r.share0:>8.2f}%{r.share4:>8.2f}%{r.rate0:>9.4f}"
          f"{r.rate4:>9.4f}   {r.share_verdict:<30} {r.rate_verdict}")
print(f"\n  wrote variants_summary.csv, winners_losers.csv, support.csv,")
print(f"        reproductive_by_band.csv, reproductive_summary.csv")
print(f"        to {OUT_DIR}   [{time.time()-t0:.0f}s]")
