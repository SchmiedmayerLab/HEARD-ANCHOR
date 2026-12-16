#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Do the stages differ in what patients write about, and is that difference stable?

Within each stage, the profile is the share every cluster holds of what patients write, computed
per patient-year and then averaged, so every patient-year counts once whatever its volume. Two
profiles are compared by the Spearman correlation of their shares and by their total variation
distance, the share of writing that would have to move to turn one into the other (0 identical,
1 disjoint).

Stability is measured by a split-half: patients are halved on a fixed seed and each half's
profiles computed independently; the distance of a stage from itself is the floor any difference
between stages has to clear.

Every profile is checked to sum to 1 before anything is read from it.

DuckDB runs with 8 GB and spills to $TMPDIR.

Inputs:
  --questions     the --out-questions of heard/24_final_clustering.py
  --episodes      the --out of 01_episode_stage_export.py
  --demographics  the --out of 03_demographics_export.py
  --families      the manual family assignment (heard/examples/cluster_families.csv shows the
                  format)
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
    description="Do the stages differ in what patients write about, and is it stable?")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--demographics", required=True, help="--out of 03_demographics_export.py")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
args = parser.parse_args()

QF = args.questions
ES = args.episodes
DEM = args.demographics
FAM = args.families
TMP = os.environ.get("TMPDIR", "/tmp")
SEED = 20260824
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
t0 = time.time()


def step(m):
    print(f"\n  [{time.time()-t0:6.0f}s] {m}", flush=True)


con = duckdb.connect()
for s in ["SET memory_limit='8GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)
for p in (QF, ES, DEM, FAM):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
print("  inputs present")

step("step 1/3: per-patient-year composition")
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
con.execute("""CREATE TABLE cnt AS SELECT pat_map_id, yr, cluster, COUNT(*) AS n
               FROM j WHERE cluster >= 0 GROUP BY 1,2,3""")
con.execute("""CREATE TABLE tot AS SELECT pat_map_id, yr, SUM(n) AS n FROM cnt GROUP BY 1,2""")
# THE SHARE IS PER PATIENT-YEAR. A share-of-sums would let one prolific writer
# outweigh fifty ordinary ones; this way every patient-year counts once.
con.execute(f"""
    CREATE TABLE comp AS
    SELECT p.pat_map_id, p.yr, p.stage, c.cluster,
           c.n * 1.0 / t.n AS share, t.n AS n_total,
           d.sex, p.yr - CAST(STRFTIME(d.birth_date,'%Y') AS INT) AS age,
           CASE WHEN ABS(HASH(p.pat_map_id || '|{SEED}')) % 2 = 0 THEN 'A' ELSE 'B' END AS half
    FROM panel p
    JOIN cnt c ON c.pat_map_id=p.pat_map_id AND c.yr=p.yr
    JOIN tot t ON t.pat_map_id=p.pat_map_id AND t.yr=p.yr
    LEFT JOIN read_parquet('{DEM}') d ON d.pat_map_id=p.pat_map_id
""")
py = con.execute("SELECT COUNT(DISTINCT (pat_map_id, yr)) FROM comp").fetchone()[0]
pan = con.execute("SELECT COUNT(*) FROM panel").fetchone()[0]
print(f"  panel patient-years                        {pan:,}")
print(f"  with at least one CLUSTERED question       {py:,} = {100*py/pan:.1f}%")

fam = pd.read_csv(FAM)[["cluster", "name"]]


def profile(where=""):
    """Composition profile per stage: shares summing to 1 across topics.

    The denominator is every patient-year in the stage, not only those that mention the
    topic. `comp` is sparse - a row exists only where a patient-year used that cluster - so
    AVG(share) would give the mean share among those who mention it, an intensity and not a
    composition. Dividing the sum by the stage's own patient-year count makes the absent
    topics contribute zero, which is what they are.
    """
    den = con.execute(f"""
        SELECT stage, COUNT(DISTINCT (pat_map_id, yr)) AS n_py
        FROM comp {where} GROUP BY 1
    """).df()
    d = con.execute(f"""
        SELECT stage, cluster, SUM(share) AS s FROM comp {where} GROUP BY 1,2
    """).df().merge(den, on="stage").merge(fam, on="cluster")
    d["share"] = d.s / d.n_py
    P = d.pivot(index="name", columns="stage", values="share").fillna(0)
    # A profile must sum to 1 across topics. Anything else means the denominator is wrong.
    bad = {c: round(P[c].sum(), 4) for c in P.columns if abs(P[c].sum() - 1) > 0.02}
    if bad:
        print(f"  *** PROFILE DOES NOT SUM TO 1: {bad} - do not read the numbers below ***")
    return P


step("step 2/3: how different are the stage profiles?")
P = profile()
print(f"  {len(P)} topics across {P.shape[1]} stages\n")
print(f"  {'pair':<22}{'Spearman':>10}{'total abs. difference':>24}")
rows = []
for x, y in itertools.combinations([s for s in STAGES if s in P.columns], 2):
    rho = spearmanr(P[x], P[y]).statistic
    tvd = 0.5 * np.abs(P[x] - P[y]).sum()   # total variation distance between two profiles
    rows.append({"pair": f"{x[6]} vs {y[6]}", "rho": rho, "tvd": tvd})
    print(f"  Stage {x[6]} vs Stage {y[6]:<10}{rho:>10.3f}{tvd:>23.3f}")
R = pd.DataFrame(rows)
print(f"\n  median Spearman {R.rho.median():.3f} | median total variation {R.tvd.median():.3f}")

step("step 3/3: is the profile reproducible? split-half on seed " + str(SEED))
PA, PB = profile("WHERE half='A'"), profile("WHERE half='B'")
print(f"  {'stage':<12}{'rho A vs B':>12}{'total variation':>18}")
for s in [x for x in STAGES if x in PA.columns and x in PB.columns]:
    print(f"  {s:<12}{spearmanr(PA[s], PB[s]).statistic:>12.3f}"
          f"{0.5*np.abs(PA[s]-PB[s]).sum():>18.4f}")

step("done")
