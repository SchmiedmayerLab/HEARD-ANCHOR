#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Clustered questions per patient-year at each of the five stages, and the factor from stage 0 to
stage 4.

A rate needs a patient-year count, and there are two candidates: every panel row in the stage, or
only the rows carrying at least one clustered question. The rate reported is on every panel row;
the other is printed beside it.

DuckDB runs with 6 GB and spills to $TMPDIR.

Inputs:
  --questions  the --out-questions of heard/24_final_clustering.py
  --episodes   the --out of 01_episode_stage_export.py
Output:
  --out        CSV, one row per stage: questions, patient-years on both bases, and both rates
"""
import argparse
import os
import sys
import time

import duckdb

parser = argparse.ArgumentParser(
    description="Clustered questions per patient-year at each stage.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--out", required=True, help="output CSV")
args = parser.parse_args()

QF = args.questions
ES = args.episodes
OUT = args.out
TMP = os.environ.get("TMPDIR", "/tmp")
t0 = time.time()

con = duckdb.connect()
for s in ["SET memory_limit='6GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)
for p in (QF, ES):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
print("  inputs present")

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
con.execute("""CREATE TABLE cnt AS SELECT pat_map_id, yr, COUNT(*) AS n
               FROM j WHERE cluster >= 0 GROUP BY 1,2""")
n_pan = con.execute("SELECT COUNT(*) FROM panel").fetchone()[0]
n_cl = con.execute("SELECT COUNT(*) FROM cnt").fetchone()[0]
print(f"  panel patient-years {n_pan:,}; "
      f"with a clustered question {n_cl:,} ({100*n_cl/n_pan:.1f}%)")

d = con.execute("""
    SELECT p.stage,
           COUNT(*)                             AS py_all,
           COUNTIF(c.n IS NOT NULL)             AS py_with,
           COALESCE(SUM(c.n), 0)                AS questions
    FROM panel p
    LEFT JOIN cnt c ON c.pat_map_id = p.pat_map_id AND c.yr = p.yr
    GROUP BY 1 ORDER BY 1
""").df()
d["rate_all"] = d.questions / d.py_all
d["rate_with"] = d.questions / d.py_with

print(f"\n{'='*92}\n  CLUSTERED QUESTIONS PER PATIENT-YEAR, ALL FIVE STAGES\n{'='*92}\n")
print(f"  {'stage':<10}{'questions':>14}{'patient-years':>16}{'rate':>9}"
      f"{'  |':>4}{'py with a question':>21}{'rate':>9}")
for r in d.itertuples():
    print(f"  {r.stage:<10}{r.questions:>14,}{r.py_all:>16,}{r.rate_all:>9.3f}"
          f"{'  |':>4}{r.py_with:>21,}{r.rate_with:>9.3f}")
print(f"  {'total':<10}{d.questions.sum():>14,}{d.py_all.sum():>16,}")

r = d.set_index("stage").rate_all
print(f"\n  factor Stage 0 to Stage 4: {float(r['Stage_4'])/float(r['Stage_0']):.2f}\n")
d.round(6).to_csv(OUT, index=False)
print(f"  wrote {OUT}   [{time.time()-t0:.0f}s]")
