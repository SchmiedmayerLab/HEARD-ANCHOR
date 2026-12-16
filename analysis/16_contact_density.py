#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Contact density per patient-year, and the stage profiles standardised on it.

The script measures clinical contact per panel patient-year and recomputes the stage profiles at
one contact density.

WHAT COUNTS AS CONTACT. A clinical contact is an occasion at which the patient is seen, in person
or at a live video or telephone visit: the occasions at which measurement happens. Written or
telephone communication (messages, calls, triage, refills, e-visits) is excluded, because it is the
outcome or its twin and carries almost no measurement; scheduling records, orders, documentation,
scans, letters, billing and imported records are excluded because nobody was seen. A narrower
count, physician visits only, is exported beside it for description, and the excluded
communications are counted for context.

TWO MEASURES PER PATIENT-YEAR
  n_clin        distinct clinical-contact encounters (the list CLIN below), erroneous types out
  n_meas_days   distinct days with a vital sign (blood pressure or BMI on any non-erroneous
                encounter) or a laboratory result
Only patients who wrote a patient medical advice request are exported, the corpus's own frame, and
panel patient-years without a density row count as zero contact.

PART A reports contact per stage: median, quartiles and mean of both measures, the share of years
without a clinical contact, the physician visits and the excluded communications, and the density
bands (quintiles of clinical contacts over the panel patient-years). PART B standardises the stage
profiles on the density bands, with the method of 07_composition_by_age_sex.py and the same
support rule, beside the unstandardised and the age-by-sex standardised profiles.

The export reads BigQuery with PROJECT_ID, SOURCE_DATASET, YEAR_START and YEAR_END from the
environment and is skipped when --density exists. DuckDB runs with 48 GB and spills to $TMPDIR.

Inputs:
  --questions     the --out-questions of heard/24_final_clustering.py
  --episodes      the --out of 01_episode_stage_export.py
  --demographics  the --out of 03_demographics_export.py
  --families      the manual family assignment (heard/examples/cluster_families.csv shows the
                  format)
  --density       the density export, written here on the first run
Output:
  --out-dir       variants.csv (one row per variant with the metrics) and winners_losers.csv
                  (the change of each theme from stage 0 to 4 under each variant)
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
    description="Contact density, and the stage profiles standardised on it.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--demographics", required=True, help="--out of 03_demographics_export.py")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--density", required=True,
                    help="density export (parquet), written on the first run")
parser.add_argument("--out-dir", required=True, help="directory for the two result tables")
args = parser.parse_args()

QF = args.questions
ES = args.episodes
DEM = args.demographics
FAM = args.families
DENS = args.density
OUT_DIR = args.out_dir
TMP = os.environ.get("TMPDIR", "/tmp")
MIN_SUPPORT = 1000
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
AGE_GROUP_OF = {"u30": "u40", "30s": "u40", "40s": "40s", "50s": "50s", "60s": "60s", "70s": "70p",
                "80p": "70p"}
GLP_MERGE_SQL = "CASE WHEN cluster = 15 THEN 14 ELSE cluster END"

CLIN = ["Office Visit", "Hospital Encounter", "Telemedicine", "Telemedicine Visit-Phone", "Procedure Visit",
        "Clinical Support", "PANES VISIT", "Prenatal visit", "Postpartum", "Lab Draw", "REI Lab", "LPCH Vitals",
        "Surgery", "Ancillary Procedure", "Immunization", "Immunotherapy", "Intake", "Physical Therapy",
        "Occupational Therapy", "Speech Therapy", "Nutrition", "Cardiac Rehab", "Pulmonary Rehab",
        "Audiology Visit", "Device Check Visit", "Sleep Study", "Cardiopulmonary", "AMB Care Pharmacist Visit",
        "Pharmacy Visit", "Anticoagulation Monitoring", "Anti-coag visit", "Anti Coag SHC", "Lipid Monitoring",
        "Non-Epic Clinic Visit", "Offsite Visit (SNF, Dialysis, Outside Hospital)",
        "Offsite Visit (Home Visit, Board & Care)", "Off Site Visit", "Patient Off Site Visit", "Allied Health",
        "Social Work", "Education", "Lactation Encounter", "Concierge", "Ophth Exam", "Contact Lens Teaching",
        "Hospital"]
MD = ["Office Visit", "Telemedicine", "Telemedicine Visit-Phone", "Hospital Encounter"]
COMM = ["Patient Message", "E-Visit", "Telephone", "Nurse Triage", "AntiCoag Telephone Follow-up", "Refill",
        "Questionnaire Series Submission", "Patient Outreach", "Results Follow-Up"]

t0 = time.time()
def step(m): print(f"\n  [{time.time()-t0:5.0f}s] {m}", flush=True)
def sqllist(xs): return ", ".join("'" + x.replace("'", "\\'") + "'" for x in xs)

print("=" * 100)
print("contact density, and the cross-section standardised on it")
print("=" * 100)

# ------------------------------------------------------------------ the export
if not os.path.exists(DENS):
    step("step 0: exporting contact density per patient-year from BigQuery (Storage API)")
    from google.cloud import bigquery
    PROJECT = os.environ["PROJECT_ID"]
    SRC = f"{PROJECT}.{os.environ['SOURCE_DATASET']}"
    Y0, Y1 = int(os.environ["YEAR_START"]), int(os.environ["YEAR_END"])
    SQL = f"""
    WITH writers AS (
      SELECT DISTINCT pat_map_id FROM `{SRC}.messaging`
      WHERE message_type = 'Patient Medical Advice Request'
    ),
    enc AS (
      SELECT pat_map_id, pat_enc_csn_id, DATE(contact_date) AS d, enc_type,
             (bp_systolic IS NOT NULL OR bmi IS NOT NULL) AS has_vital
      FROM `{SRC}.encounters`
      WHERE pat_map_id IN (SELECT pat_map_id FROM writers)
        AND enc_type NOT IN ('Erroneous Encounter', 'Erroneous Telephone Encounter')
        AND EXTRACT(YEAR FROM contact_date) BETWEEN {Y0} AND {Y1}
    ),
    enc_py AS (
      SELECT pat_map_id, EXTRACT(YEAR FROM d) AS yr,
             COUNT(DISTINCT IF(enc_type IN ({sqllist(CLIN)}), pat_enc_csn_id, NULL)) AS n_clin,
             COUNT(DISTINCT IF(enc_type IN ({sqllist(MD)}),   pat_enc_csn_id, NULL)) AS n_md,
             COUNT(DISTINCT IF(enc_type IN ({sqllist(COMM)}), pat_enc_csn_id, NULL)) AS n_comm
      FROM enc GROUP BY 1, 2
    ),
    meas AS (
      SELECT pat_map_id, d FROM enc WHERE has_vital
      UNION DISTINCT
      SELECT pat_map_id, DATE(result_time) FROM `{SRC}.lab_result`
       WHERE result_time IS NOT NULL AND EXTRACT(YEAR FROM result_time) BETWEEN {Y0} AND {Y1}
         AND pat_map_id IN (SELECT pat_map_id FROM writers)
    ),
    meas_py AS (SELECT pat_map_id, EXTRACT(YEAR FROM d) AS yr, COUNT(DISTINCT d) AS n_meas_days FROM meas GROUP BY 1, 2)
    SELECT pat_map_id, yr, COALESCE(n_clin, 0) AS n_clin, COALESCE(n_md, 0) AS n_md,
           COALESCE(n_comm, 0) AS n_comm, COALESCE(n_meas_days, 0) AS n_meas_days
    FROM enc_py FULL OUTER JOIN meas_py USING (pat_map_id, yr)
    """
    dens = bigquery.Client(project=PROJECT).query(SQL).to_dataframe(create_bqstorage_client=True)
    dens.to_parquet(DENS, index=False)
    step(f"  wrote {DENS}: {len(dens):,} patient-years, {dens.pat_map_id.nunique():,} patients")
else:
    step(f"step 0: {os.path.basename(DENS)} present, reusing")

for p in (QF, ES, DEM, FAM, DENS):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
for s in ["SET memory_limit='48GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)
fam = pd.read_csv(FAM)[["cluster", "name", "family"]]
fam114 = fam[fam.cluster != 15].copy()
fam114.loc[fam114.cluster == 14, "name"] = "GLP-1 (both clusters)"
NAME = dict(zip(fam114.cluster, fam114.name))
# ------------------------------------------------------------------ shared tables
step("step 1/3: episodes, panel, demographics, density")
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
con.execute(f"""
    CREATE TABLE dem AS
    SELECT pat_map_id, sex,
           CASE WHEN UPPER(TRIM(CAST(sex AS VARCHAR))) IN ('F','FEMALE') THEN 'F'
                WHEN UPPER(TRIM(CAST(sex AS VARCHAR))) IN ('M','MALE') THEN 'M' ELSE 'U' END AS sexk,
           CAST(STRFTIME(birth_date, '%Y') AS INT) AS birth_yr
    FROM read_parquet('{DEM}')
""")
con.execute(f"CREATE TABLE dens AS SELECT * FROM read_parquet('{DENS}')")
con.execute("""
    CREATE TABLE pd_ AS
    SELECT p.pat_map_id, p.yr, p.stage,
           COALESCE(d.n_clin, 0) AS n_clin, COALESCE(d.n_md, 0) AS n_md,
           COALESCE(d.n_comm, 0) AS n_comm, COALESCE(d.n_meas_days, 0) AS n_meas_days,
           (d.pat_map_id IS NULL) AS no_row
    FROM panel p LEFT JOIN dens d USING (pat_map_id, yr)
""")
PD = con.execute("SELECT stage, n_clin, n_md, n_comm, n_meas_days, no_row FROM pd_").df()
q = np.quantile(PD.n_clin, [0.2, 0.4, 0.6, 0.8])
EDGES = sorted(set(float(x) for x in q))
# band = number of quintile edges strictly below the count; with ties the realised bands are fewer
DB_SQL = " + ".join(f"CAST(n_clin > {e} AS INT)" for e in EDGES) if EDGES else "0"
con.execute(f"CREATE TABLE pdb AS SELECT *, {DB_SQL} AS dband FROM pd_")

# ------------------------------------------------------------------ PART A
step("step 2/3: PART A - contact density per panel patient-year, by stage")
print(f"\n  panel patient-years {len(PD):,}; with no density row at all (no encounter, no measurement) "
      f"{int(PD.no_row.sum()):,} ({100*PD.no_row.mean():.1f}%)")
print(f"  {'stage':<9}{'py':>10}   {'clinical contacts: median  Q1-Q3   mean':<40}{'measurement days: median  Q1-Q3   mean':<40}{'none':>7}")
for s in STAGES:
    x = PD[PD.stage == s]
    a, b = x.n_clin, x.n_meas_days
    print(f"  {s:<9}{len(x):>10,}   {a.median():>6.0f}  {a.quantile(.25):>5.0f} -{a.quantile(.75):>4.0f}  {a.mean():>7.2f}"
          f"{'':<14}{b.median():>6.0f}  {b.quantile(.25):>5.0f} -{b.quantile(.75):>4.0f}  {b.mean():>7.2f}"
          f"{'':<10}{100*(a == 0).mean():>6.1f}%")
print(f"\n  for context: physician visits (office, telemedicine, hospital) and the EXCLUDED communications")
print(f"  {'stage':<9}{'physician visits: median  mean':<34}{'messages, calls, refills (excluded): median  mean'}")
for s in STAGES:
    x = PD[PD.stage == s]
    print(f"  {s:<9}{x.n_md.median():>18.0f}{x.n_md.mean():>8.2f}{'':<10}{x.n_comm.median():>26.0f}{x.n_comm.mean():>8.2f}")
print(f"\n  density bands: quintile edges of clinical contacts over the panel patient-years {EDGES}; "
      f"band = number of edges below the count, so {len(EDGES)+1} bands")
_sb = con.execute("SELECT stage, dband FROM pdb").df()
bc = pd.crosstab(_sb.stage, _sb.dband, normalize="index") * 100
print("  share of each stage's patient-years in each band (%):")
print("  " + bc.round(1).to_string().replace("\n", "\n  "))

# ------------------------------------------------------------------ PART B
step("step 3/3: PART B - the cross-section standardised on contact density")
BAND = """CASE WHEN d.birth_yr IS NULL THEN 'NA'
               WHEN {yr} - d.birth_yr < 30 THEN 'u30' WHEN {yr} - d.birth_yr < 40 THEN '30s'
               WHEN {yr} - d.birth_yr < 50 THEN '40s' WHEN {yr} - d.birth_yr < 60 THEN '50s'
               WHEN {yr} - d.birth_yr < 70 THEN '60s' WHEN {yr} - d.birth_yr < 80 THEN '70s'
               ELSE '80p' END"""
con.execute(f"""
    CREATE TABLE pyk AS
    SELECT p.pat_map_id, p.yr, p.stage, p.dband, COALESCE(d.sexk, 'U') AS sexk, {BAND.format(yr='p.yr')} AS band
    FROM pdb p LEFT JOIN dem d USING (pat_map_id)
""")
con.execute("CREATE TABLE cnt_y AS SELECT pat_map_id, yr, cluster, COUNT(*) AS n FROM j WHERE cluster >= 0 GROUP BY 1,2,3")
con.execute(f"CREATE TABLE cnt_y114 AS SELECT pat_map_id, yr, {GLP_MERGE_SQL} AS cluster, SUM(n) AS n FROM cnt_y GROUP BY 1,2,3")
con.execute("CREATE TABLE tot_y AS SELECT pat_map_id, yr, SUM(n) AS tn FROM cnt_y GROUP BY 1,2")
K = "stage, band, sexk, dband"
Y_py = con.execute(f"SELECT {K}, COUNT(*) AS py FROM pyk GROUP BY ALL").df()
Y_comp = con.execute(f"SELECT k.stage, k.band, k.sexk, k.dband, COUNT(*) AS cpy FROM pyk k JOIN tot_y t USING (pat_map_id, yr) GROUP BY ALL").df()
Y_c = con.execute(f"""
    SELECT k.stage, k.band, k.sexk, k.dband, c.cluster, SUM(c.n) AS n, SUM(c.n * 1.0 / t.tn) AS sh
    FROM pyk k JOIN cnt_y114 c USING (pat_map_id, yr) JOIN tot_y t USING (pat_map_id, yr) GROUP BY ALL
""").df()
con.execute(f"""
    CREATE TABLE ek AS
    SELECT e.pat_map_id, e.yr, e.stage_ep AS stage, COALESCE(p.dband, 0) AS dband,
           COALESCE(d.sexk, 'U') AS sexk, {BAND.format(yr='e.yr')} AS band
    FROM (SELECT DISTINCT pat_map_id, yr, stage_ep FROM j) e
    LEFT JOIN pdb p USING (pat_map_id, yr) LEFT JOIN dem d USING (pat_map_id)
""")
E_py = con.execute(f"SELECT {K}, COUNT(*) AS py FROM ek GROUP BY ALL").df()
E_c = con.execute(f"""
    SELECT e.stage, e.band, e.sexk, e.dband, c.cluster, COUNT(*) AS n
    FROM (SELECT j.pat_map_id, j.yr, j.stage_ep, {GLP_MERGE_SQL} AS cluster FROM j WHERE j.cluster >= 0) c
    JOIN ek e ON e.pat_map_id = c.pat_map_id AND e.yr = c.yr AND e.stage = c.stage_ep
    GROUP BY ALL
""").df()


def label(v, band, sexk, db):
    if v == "published":
        return "all"
    if v == "age x sex":
        return None if band == "NA" or sexk == "U" else AGE_GROUP_OF[band] + "|" + sexk
    if v == "density":
        return f"d{db}"
    raise ValueError(v)


def strat(df, v):
    m = {k: label(v, *k) for k in df[["band", "sexk", "dband"]].drop_duplicates().itertuples(index=False, name=None)}
    out = df.copy()
    out["k"] = [m[k] for k in zip(out.band, out.sexk, out.dband)]
    return out[out.k.notna()]


def compute(v, standardise):
    ypy, ycp, yc, epy, ec = (strat(x, v) for x in (Y_py, Y_comp, Y_c, E_py, E_c))
    full = ypy.groupby(["stage", "k"]).py.sum().unstack(fill_value=0)
    sup = [k for k in full.columns if all(full.get(k, {}).get(s, 0) >= MIN_SUPPORT for s in STAGES)] \
        if v != "published" else list(full.columns)
    W = full[sup].sum(axis=0); W = W / W.sum()
    sel = lambda d: d[d.k.isin(sup)]
    ypy, ycp, yc, epy, ec = map(sel, (ypy, ycp, yc, epy, ec))
    g = lambda d, c, x: d.groupby(c)[x].sum()
    Ypy, Ycp = g(ypy, ["stage", "k"], "py"), g(ycp, ["stage", "k"], "cpy")
    Yn, Ysh = g(yc, ["stage", "k", "cluster"], "n"), g(yc, ["stage", "k", "cluster"], "sh")
    Epy, En = g(epy, ["stage", "k"], "py"), g(ec, ["stage", "k", "cluster"], "n")
    need, pyp, vol = {}, {}, {}
    for s in STAGES:
        if standardise:
            r = En.loc[s] / Epy.loc[s].reindex(En.loc[s].index.get_level_values(0)).values
            num = (r * W.reindex(r.index.get_level_values(0)).values).groupby(level=1).sum()
            need[s] = num / num.sum()
            m = Ysh.loc[s] / Ycp.loc[s].reindex(Ysh.loc[s].index.get_level_values(0)).values
            pyp[s] = (m * W.reindex(m.index.get_level_values(0)).values).groupby(level=1).sum()
            rn = Yn.loc[s].groupby(level=0).sum() / Ypy.loc[s]
            vol[s] = float((rn * W.reindex(rn.index)).sum())
        else:
            e_ = En.loc[s].groupby(level=1).sum(); need[s] = e_ / e_.sum()
            pyp[s] = Ysh.loc[s].groupby(level=1).sum() / Ycp.loc[s].sum()
            vol[s] = float(Yn.loc[s].sum() / Ypy.loc[s].sum())
    excl = 1 - full[sup].values.sum() / full.values.sum()
    return {"need": pd.DataFrame(need).fillna(0), "py": pd.DataFrame(pyp).fillna(0), "vol": vol,
            "sup": sup, "all": list(full.columns), "full": full, "excl": excl,
            "excl_by": {s: 1 - full.loc[s, sup].sum() / full.loc[s].sum() for s in STAGES}}


def tvd(a, b):
    a, b = a.align(b, fill_value=0); return 0.5 * float(np.abs(a - b).sum())


def metrics(r):
    N, P, v = r["need"], r["py"], r["vol"]
    t = (100 * N).round(3)
    t["delta"] = (t.Stage_4 - t.Stage_0).round(3)
    t["ratio"] = (t.Stage_4 / t.Stage_0).round(3).replace([np.inf, -np.inf], np.nan)
    flat = (t.delta.abs() < 0.5) & (t.ratio > 0.8) & (t.ratio < 1.25)
    w, l = t[t.delta > 0.5], t[t.delta < -0.5]
    return {"tvd_need": 100 * tvd(N.Stage_0, N.Stage_4),
            "rho_need": float(spearmanr(*N[["Stage_0", "Stage_4"]].values.T).statistic),
            "tvd_py": 100 * tvd(P.Stage_0, P.Stage_4),
            "rho_py": float(spearmanr(*P[["Stage_0", "Stage_4"]].values.T).statistic),
            "material": int((~flat).sum()), "n": len(t), "vol": v, "vol_ratio": v["Stage_4"] / v["Stage_0"],
            "n_win": len(w), "win0": w.Stage_0.sum(), "win4": w.Stage_4.sum(),
            "n_los": len(l), "los0": l.Stage_0.sum(), "los4": l.Stage_4.sum(), "table": t}


rows, RS = [], {}
for v, std in (("published", False), ("age x sex", True), ("density", True)):
    r = compute(v, std)
    m = metrics(r)
    RS[v] = (r, m)
    rows.append({"variant": v, **{k: x for k, x in m.items() if k != "table"}})
    if v != "published":
        print(f"\n  {v}: {len(r['sup'])} of {len(r['all'])} strata supported (>= {MIN_SUPPORT:,} py in every stage); "
              f"excluded share of the standard {100*r['excl']:.2f}%; by stage "
              + ", ".join(f"{s[-1]} {100*x:.2f}%" for s, x in r["excl_by"].items()))
        for k in r["all"]:
            if k not in r["sup"]:
                print(f"    NOT SUPPORTED {k:<18}" + ", ".join(f"{s[-1]} {int(r['full'].loc[s, k]):,}" for s in STAGES))
S = pd.DataFrame(rows)
print(f"\n  {'variant':<22}{'TVD need':>9}{'rho need':>9}{'TVD py':>8}{'rho py':>8}{'material':>10}"
      + "".join(f"{'vol '+s[-1]:>7}" for s in STAGES) + f"{'4/0':>6}{'winners':>12}{'losers':>12}")
for r in S.itertuples():
    print(f"  {r.variant:<22}{r.tvd_need:>9.2f}{r.rho_need:>9.3f}{r.tvd_py:>8.2f}{r.rho_py:>8.3f}{r.material:>6}/{r.n:<4}"
          + "".join(f"{r.vol[s]:>7.2f}" for s in STAGES) + f"{r.vol_ratio:>6.2f}"
          + f"{r.n_win:>4}: {r.win0:.1f}>{r.win4:.1f}{r.n_los:>4}: {r.los0:.1f}>{r.los4:.1f}")
tb = RS["published"][1]["table"]
wl = pd.DataFrame({"name": [NAME.get(c, str(c)) for c in tb.index], "published": tb.delta.values}, index=tb.index)
for v in ("age x sex", "density"):
    wl[v] = RS[v][1]["table"].delta.reindex(wl.index)
sel = wl[(wl[["published", "age x sex", "density"]].abs() > 0.5).any(axis=1)]
print(f"\n  winners and losers (delta 0 -> 4 in pp; > +0.5 or < -0.5 in any variant)")
print(f"  {'theme':<44}{'published':>10}{'age x sex':>11}{'density':>9}")
for c, r in sel.sort_values("published", ascending=False).iterrows():
    print(f"  {r['name'][:43]:<44}{r.published:>+10.2f}{r['age x sex']:>+11.2f}{r.density:>+9.2f}")
S.drop(columns=["vol"]).to_csv(f"{OUT_DIR}/variants.csv", index=False)
wl.to_csv(f"{OUT_DIR}/winners_losers.csv")
print(f"\n  wrote variants.csv, winners_losers.csv to {OUT_DIR}   [{time.time()-t0:.0f}s]")
