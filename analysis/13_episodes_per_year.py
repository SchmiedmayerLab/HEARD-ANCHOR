#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The included episodes per calendar year, with the split up to 2019 and from 2020.

Every row of the export counts, whatever its stage. The run stops unless every episode appears
once, since otherwise the counts are not counts of episodes.

Input:
  --episodes  the --out of 01_episode_stage_export.py
"""
import argparse
import os
import sys

import duckdb

parser = argparse.ArgumentParser(description="The included episodes per calendar year.")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
args = parser.parse_args()

ES = args.episodes
if not os.path.exists(ES):
    sys.exit(f"ABORT: {ES} missing.")
con = duckdb.connect()
n, n_key, n_hist = con.execute(f"""
    SELECT COUNT(*), COUNT(DISTINCT final_episode_id),
           COUNT(*) FILTER (WHERE episode_year <= 2019)
    FROM read_parquet('{ES}')
""").fetchone()
print("=" * 72)
print("episodes per calendar year, on the included episode set")
print("=" * 72)
print(f"  rows {n:,}; distinct episodes {n_key:,}; up to 2019 {n_hist:,}, from 2020 {n - n_hist:,}")
if n_key != n:
    sys.exit("\n  *** STOP: an episode appears more than once. ***")
d = con.execute(f"""
    SELECT episode_year AS year, COUNT(*) AS episodes
    FROM read_parquet('{ES}') GROUP BY 1 ORDER BY 1
""").df()
print(f"\n  {'year':>6}{'episodes':>14}")
for r in d.itertuples():
    print(f"  {r.year:>6}{r.episodes:>14,}")
print(f"\n  total {int(d.episodes.sum()):,}")
