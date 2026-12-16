#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Leak exclusion list from the leak census.

Reads the census written by 14_leak_census.py and keeps the matches with the verdict LEAK;
COLLISION and NO TRANSCRIPT rows are not leaks. Writes the distinct episode ids of those
matches as one column, final_episode_id, which the question steps use to drop these episodes.

The list excludes whole episodes, not single questions: the other questions of a leaked episode
are dropped with it. A census with a header only yields an empty list.

Inputs:
  --census  the CSV written by 14_leak_census.py (its --out)
Output:
  --out     parquet with one column, final_episode_id
"""
import argparse
import os
import sys

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(description="Leak exclusion list from the leak census.")
parser.add_argument("--census", required=True, help="CSV written by 14_leak_census.py")
parser.add_argument("--out", required=True, help="output parquet")
args = parser.parse_args()

CENSUS = args.census
OUT = args.out

if not os.path.exists(CENSUS):
    sys.exit(f"missing: {CENSUS}")

print("=" * 78)
print("leak exclusion list")
print("=" * 78)

d = pd.read_csv(CENSUS)
# COLLISION rows are not leaks: the text is in the transcript, so the extraction is faithful
# and the episode stays. NO TRANSCRIPT rows cannot be judged and stay as well.
leaks = d[d.verdict == "LEAK"].copy()
print(f"  {len(d)} matches | {len(leaks)} leaks | "
      f"{len(d) - len(leaks)} other verdicts kept")
ids = pd.Series(sorted(set(leaks.final_episode_id.astype(str))))
print(f"\n  {len(leaks)} leaked questions across {len(ids):,} distinct episodes")

pq.write_table(pa.table({"final_episode_id": pa.array(ids.tolist(), type=pa.large_string())}),
               OUT)
print(f"\nwrote {OUT}  ({len(ids):,} episode ids)")
