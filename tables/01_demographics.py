#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Every cell of the demographics table, on one population: the panel, with the stage of a
patient-year its lowest episode stage of the year.

Each variable uses its own denominator of recorded values, and the unrecorded are counted:
  age        year minus birth year, median (p25-p75), over years with a birth year
  female     F / (F + M), over years with sex recorded
  English    the base table's language LIKE 'ENGLISH%', over all years (unrecorded language counts
             as not English)
  race       the year layer's canonical_race, count and share of the stage's patient-years
The total row pools all stages; its patient count is distinct patients over the panel. The table
is printed cell by cell and as LaTeX rows, and written as CSV. The column of all staged patients
of one calendar year is the row of that year in 18_stage_mix.sql.

Two exports are read, and written on the first run from BigQuery with PROJECT_ID and WORK_DATASET
from the environment: the year layer's sex and race per patient-year, and the base table's
language per patient.

Inputs:
  --questions     the --out-questions of heard/24_final_clustering.py
  --episodes      the --out of 01_episode_stage_export.py
  --demographics  the --out of 03_demographics_export.py
  --layer         the export of sex and race per patient-year (parquet), written on the first run
  --base          the export of language per patient (parquet), written on the first run
Output:
  --out           CSV, the table
"""
import argparse
import os
import sys

import duckdb
import pandas as pd

parser = argparse.ArgumentParser(description="Every cell of the demographics table, on the panel.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--demographics", required=True, help="--out of 03_demographics_export.py")
parser.add_argument("--layer", required=True, help="sex and race per patient-year (parquet)")
parser.add_argument("--base", required=True, help="language per patient (parquet)")
parser.add_argument("--out", required=True, help="output CSV, the table")
args = parser.parse_args()

QF, ES, DEM = args.questions, args.episodes, args.demographics
LAYER, BASE, OUT = args.layer, args.base, args.out
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
RACES = ["White", "Asian", "Black", "Pacific Islander", "Native American", "Other", "Unknown"]

if not (os.path.exists(LAYER) and os.path.exists(BASE)):
    from google.cloud import bigquery
    PROJECT = os.environ["PROJECT_ID"]
    DS = f"{PROJECT}.{os.environ['WORK_DATASET']}"
    bq = bigquery.Client(project=PROJECT)
    bq.query(f"""
        SELECT pat_map_id, anchor_year, ckm_stage, sex_norm, canonical_race
        FROM `{DS}.cohort_ckm_staged_by_year` WHERE ckm_stage LIKE 'Stage%'
    """).to_dataframe(create_bqstorage_client=True).to_parquet(LAYER, index=False)
    bq.query(f"SELECT pat_map_id, language FROM `{DS}.cohort_base`") \
      .to_dataframe(create_bqstorage_client=True).to_parquet(BASE, index=False)

for p in (QF, ES, DEM, LAYER, BASE):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
con.execute("SET threads=8")
con.execute(f"""
    CREATE TABLE st AS SELECT final_episode_id, MIN(ckm_stage) AS stage, MIN(episode_year) AS yr
    FROM read_parquet('{ES}') WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1
""")
con.execute(f"""
    CREATE TABLE panel AS SELECT q.pat_map_id, st.yr, MIN(st.stage) AS stage
    FROM (SELECT final_episode_id, pat_map_id FROM read_parquet('{QF}')) q
    JOIN st USING (final_episode_id) GROUP BY 1, 2
""")
con.execute(f"""
    CREATE TABLE t AS
    SELECT p.pat_map_id, p.yr, p.stage,
           p.yr - CAST(STRFTIME(d.birth_date, '%Y') AS INT) AS age,
           CASE WHEN UPPER(TRIM(CAST(d.sex AS VARCHAR))) IN ('F','FEMALE') THEN 'F'
                WHEN UPPER(TRIM(CAST(d.sex AS VARCHAR))) IN ('M','MALE') THEN 'M' END AS sex,
           b.language, l.canonical_race AS race
    FROM panel p
    LEFT JOIN read_parquet('{DEM}') d USING (pat_map_id)
    LEFT JOIN read_parquet('{BASE}') b USING (pat_map_id)
    LEFT JOIN read_parquet('{LAYER}') l ON l.pat_map_id = p.pat_map_id AND l.anchor_year = p.yr
""")
AGG = """COUNT(*) AS py, COUNT(DISTINCT pat_map_id) AS patients,
         QUANTILE_DISC(age, 0.25) AS a25, QUANTILE_DISC(age, 0.5) AS a50d,
         QUANTILE_DISC(age, 0.75) AS a75,
         COUNT(*) FILTER (WHERE age IS NULL) AS age_na,
         COUNT(*) FILTER (WHERE sex = 'F') AS fem, COUNT(*) FILTER (WHERE sex IS NOT NULL) AS sex_rec,
         COUNT(*) FILTER (WHERE UPPER(language) LIKE 'ENGLISH%') AS eng, COUNT(*) FILTER (WHERE language IS NULL) AS lang_na,
         COUNT(*) FILTER (WHERE race IS NULL) AS race_na"""
S = con.execute(f"SELECT stage, {AGG} FROM t GROUP BY 1 ORDER BY 1").df().set_index("stage")
T = con.execute(f"SELECT 'Total' AS stage, {AGG} FROM t").df().set_index("stage")
R = con.execute("SELECT stage, race, COUNT(*) AS n FROM t GROUP BY 1, 2").df()
RT = R.groupby("race", as_index=False).n.sum().assign(stage="Total")
R = pd.concat([R, RT], ignore_index=True)
A = pd.concat([S, T])

print("=" * 96)
print("the panel demographics table, every cell")
print("=" * 96)
others = sorted(set(R.race.dropna()) - set(RACES))
if others:
    sys.exit(f"  *** STOP: race values outside the seven categories: {others} ***")

cols = STAGES + ["Total"]
head = ["Stage 0", "Stage 1", "Stage 2", "Stage 3", "Stage 4", "Total"]
fmt_n = lambda v: f"{int(v):,}"
fmt_p = lambda n, d: f"{int(n):,} ({100 * n / d:.1f})"
rows = [("Patient-years", [fmt_n(A.loc[c, "py"]) for c in cols]),
        ("Patients", [fmt_n(A.loc[c, "patients"]) for c in cols]),
        ("Age in the year, median (IQR)", [f"{int(A.loc[c, 'a50d'])} ({int(A.loc[c, 'a25'])}-{int(A.loc[c, 'a75'])})" for c in cols]),
        ("Female, %", [f"{100 * A.loc[c, 'fem'] / A.loc[c, 'sex_rec']:.1f}" for c in cols]),
        ("English, %", [f"{100 * A.loc[c, 'eng'] / A.loc[c, 'py']:.1f}" for c in cols])]
for race in RACES:
    rows.append((f"{race}, n (%)", [fmt_p(R[(R.stage == c) & (R.race == race)].n.sum(), A.loc[c, "py"]) for c in cols]))
print("\n  THE TABLE, cell by cell (counts with thousands separators, shares to one decimal)")
w = 18
print(f"  {'':<32}" + "".join(f"{h:>{w}}" for h in head))
for lab, vals in rows:
    print(f"  {lab:<32}" + "".join(f"{v:>{w}}" for v in vals))
print(f"\n  unrecorded, patient-years: age {', '.join(fmt_n(A.loc[c, 'age_na']) for c in cols)}; "
      f"sex {', '.join(fmt_n(A.loc[c, 'py'] - A.loc[c, 'sex_rec']) for c in cols)}; "
      f"language {', '.join(fmt_n(A.loc[c, 'lang_na']) for c in cols)}; race {', '.join(fmt_n(A.loc[c, 'race_na']) for c in cols)}")
print(f"  (order: Stage 0, 1, 2, 3, 4, Total)")
print("\n  LaTeX rows (& between cells, \\\\ at the end; en dash in the IQR)")
for lab, vals in rows:
    print("  " + lab.replace("%", r"\%") + " & " + " & ".join(v.replace("-", "--") for v in vals) + r" \\")
pd.DataFrame({lab: vals for lab, vals in rows}, index=head).T.to_csv(OUT)
print(f"\n  wrote {OUT}")
