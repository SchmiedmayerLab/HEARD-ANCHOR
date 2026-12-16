#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The stage of every patient over the years: follow-up, and the first observed stage against the
last.

The panel holds one row per patient and calendar year in which the patient wrote, with that year's
stage, and every summary is per patient. It reports follow-up (years per patient and how many
reach one, two, three, five and ten years) and the first observed stage against the last.

It also writes the clustered questions per patient-year by stage.

DuckDB runs with 4 GB and spills to $TMPDIR; a compute node is far faster than a shared login
node.

Inputs:
  --questions  the --out-questions of heard/24_final_clustering.py
  --episodes   the --out of 01_episode_stage_export.py
Outputs:
  --out        CSV, one row per patient: years, first and last year and stage, stages seen, net
               change
               and beside it <out>_volume.csv: patients, patient-years and clustered questions per
               patient-year, by stage
"""
import argparse
import os
import sys
import time

import duckdb
import pandas as pd

parser = argparse.ArgumentParser(
    description="Follow-up, and the first observed stage against the last.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--out", required=True, help="output CSV, one row per patient")
args = parser.parse_args()

QF = args.questions
ES = args.episodes
OUT = args.out
TMP = os.environ.get("TMPDIR", "/tmp")
t0 = time.time()


def step(m):
    print(f"  [{time.time()-t0:6.0f}s] {m}", flush=True)


con = duckdb.connect()
for s in ["SET memory_limit='4GB'", f"SET temp_directory='{TMP}'", "SET threads=4",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=true",
          "SET progress_bar_time=2000"]:
    con.execute(s)
print(f"duckdb: 4 GB, spill to {TMP}, 4 threads", flush=True)

for path, cols in {QF: ["final_episode_id", "pat_map_id"],
                   ES: ["final_episode_id", "ckm_stage", "episode_year"]}.items():
    have = set(con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").df().column_name)
    miss = [c for c in cols if c not in have]
    print(f"  {os.path.basename(path)}: " + ("ok" if not miss else f"MISSING {miss}"))
    if miss:
        sys.exit("ABORT: schema check failed.")

step("step 1/2: patient-year panel")
con.execute(f"""
    CREATE TABLE st AS
    SELECT final_episode_id,
           MIN(ckm_stage) AS ckm_stage, MIN(episode_year) AS episode_year
    FROM read_parquet('{ES}')
    WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1
""")
con.execute(f"""
    CREATE TABLE q AS
    -- cluster is carried so the volume export below can count clustered questions; the
    -- panel itself does not use it.
    SELECT final_episode_id, pat_map_id, cluster FROM read_parquet('{QF}')
""")
# The panel keys on the patient alone, so a patient observed over many years is one trajectory.
con.execute("""
    CREATE TABLE panel AS
    SELECT q.pat_map_id, st.episode_year AS yr, MIN(st.ckm_stage) AS stage
    FROM q JOIN st USING (final_episode_id)
    GROUP BY 1, 2
""")
con.execute("""
    CREATE TABLE pr AS
    SELECT *, CAST(SUBSTR(stage, 7, 1) AS INT) AS sr FROM panel
""")
n_pt = con.execute("SELECT COUNT(DISTINCT pat_map_id) FROM panel").fetchone()[0]
n_py = con.execute("SELECT COUNT(*) FROM panel").fetchone()[0]
step(f"step 1 done: {n_pt:,} patients, {n_py:,} patient-years")

# ---------------------------------------------------------------- follow-up and net movement
step("step 2/2: follow-up and net trajectory")
pat = con.execute("""
    WITH f AS (
        SELECT pat_map_id, COUNT(*) AS years,
               MIN(yr) AS y0, MAX(yr) AS y1,
               MIN(sr) AS min_sr, MAX(sr) AS max_sr,
               COUNT(DISTINCT sr) AS n_stages
        FROM pr GROUP BY 1
    ),
    ends AS (
        SELECT pat_map_id, ARG_MIN(sr, yr) AS first_sr, ARG_MAX(sr, yr) AS last_sr
        FROM pr GROUP BY 1
    )
    SELECT f.*, e.first_sr, e.last_sr, e.last_sr - e.first_sr AS net
    FROM f JOIN ends e USING (pat_map_id)
""").df()
step(f"step 2 done: {len(pat):,} patients summarised")

print("\n" + "=" * 100)
print("FOLLOW-UP")
print("=" * 100)
print(f"  patients                                {len(pat):>12,}")
print(f"  patient-years                           {n_py:>12,}")
print(f"  mean years per patient                  {pat.years.mean():>12.2f}")
print(f"  median                                  {pat.years.median():>12.0f}")
for k in [1, 2, 3, 5, 10]:
    m = (pat.years >= k).sum()
    print(f"  with at least {k:>2} year{'s' if k > 1 else ' '}                    "
          f"{m:>12,}  ({100*m/len(pat):.1f}%)")
print(f"  observed in more than one stage         {(pat.n_stages > 1).sum():>12,}  "
      f"({100*(pat.n_stages > 1).mean():.1f}%)")

print("\n" + "=" * 100)
print("NET TRAJECTORY - first observed stage against last")
print("=" * 100)
for lab, m in [("progressed (last > first)", pat.net > 0),
               ("unchanged", pat.net == 0),
               ("regressed (last < first)", pat.net < 0)]:
    print(f"  {lab:<38}{m.sum():>12,}  ({100*m.mean():.1f}%)")
print(f"\n  mean net change across all patients     {pat.net.mean():>+12.3f} stages")
print(f"  among those who progressed              {pat[pat.net > 0].net.mean():>+12.2f} stages")
print(f"  among those who regressed               {pat[pat.net < 0].net.mean():>+12.2f} stages")

ct = pd.crosstab(pat.first_sr, pat.last_sr)
print("\n  first stage (rows) against last stage (columns), patients")
print(ct.to_string())
print("\n  as row percentages")
print((100 * ct.div(ct.sum(axis=1), axis=0)).round(1).to_string())

pat.round(3).to_csv(OUT, index=False)

# Volume per stage: the clustered questions a patient asks in a year while in each stage.
vol = con.execute("""
    SELECT p.stage, COUNT(DISTINCT p.pat_map_id) AS patients,
           COUNT(*) AS patient_years,
           COALESCE(SUM(qq.n), 0) * 1.0 / COUNT(*) AS questions_per_patient_year
    FROM panel p
    LEFT JOIN (SELECT q.pat_map_id, st.episode_year AS yr, COUNT(*) AS n
               FROM q JOIN st USING (final_episode_id)
               WHERE q.cluster >= 0 GROUP BY 1, 2) qq USING (pat_map_id, yr)
    GROUP BY 1 ORDER BY 1
""").df()
vol.round(4).to_csv(OUT.replace(".csv", "_volume.csv"), index=False)
print("\n  clustered questions per patient-year, by stage:")
print(vol.round(3).to_string(index=False))
print(f"  wrote {OUT.replace('.csv', '_volume.csv')}")

print(f"wrote {OUT}")
print(f"total {time.time()-t0:.0f}s")
