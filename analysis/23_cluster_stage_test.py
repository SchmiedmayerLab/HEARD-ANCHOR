#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The chi-square statistic of the cluster-by-stage table: every clustered need counted in the cell
of its cluster and the stage of its episode, on the 115 clusters of the map and the five stages.
The expected counts are those of independence, the outer product of the margins over the total.
The script prints the table's size, the statistic, its degrees of freedom and the p-value from
the chi-square distribution, which at this number of needs is zero in double precision.
DuckDB runs with 16 GB and spills to $TMPDIR.
Inputs:
  --questions  the --out-questions of heard/24_final_clustering.py
  --episodes   the --out of 01_episode_stage_export.py
"""
import argparse
import os

import duckdb
import numpy as np
from scipy.stats import chi2 as chi2dist

parser = argparse.ArgumentParser(description="The chi-square of the cluster-by-stage table.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
args = parser.parse_args()

STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
con = duckdb.connect()
for s in ("SET memory_limit='16GB'", f"SET temp_directory='{os.environ.get('TMPDIR', '/tmp')}'",
          "SET preserve_insertion_order=false"):
    con.execute(s)
tab = con.execute(f"""
    SELECT q.cluster, e.ckm_stage, COUNT(*) AS n
    FROM read_parquet('{args.questions}') q
    JOIN (SELECT final_episode_id, MIN(ckm_stage) AS ckm_stage
          FROM read_parquet('{args.episodes}')
          WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
          GROUP BY 1) e USING (final_episode_id)
    WHERE q.cluster >= 0
    GROUP BY 1, 2""").df()
O = tab.pivot(index="cluster", columns="ckm_stage", values="n").reindex(columns=STAGES) \
       .fillna(0).to_numpy(dtype=float)
N = O.sum()
E = np.outer(O.sum(axis=1), O.sum(axis=0)) / N
chi2 = float(((O - E) ** 2 / E).sum())
df = (O.shape[0] - 1) * (O.shape[1] - 1)
p = float(chi2dist.sf(chi2, df))
print(f"  clusters {O.shape[0]} x stages {O.shape[1]}, clustered needs {int(N):,}")
print(f"  chi-square {chi2:,.0f} on {df} degrees of freedom")
print(f"  p = {p:.3e}" + ("  (zero in double precision)" if p == 0 else ""))
