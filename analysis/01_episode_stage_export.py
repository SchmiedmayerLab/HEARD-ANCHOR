#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Export of the stage and year of every included episode, the link from questions to the stage axis.

The question table carries neither stage nor year, and approximating the stage from the patient
rather than from the calendar year of the episode would lose the time-anchoring that the year
layer exists to provide. This writes one row per included episode from episodes_staged (written by
heard/06_episodes_staged.sql): final_episode_id, ckm_stage, stage_4ab and the calendar year in
which the episode started. The analyses join questions to it by final_episode_id, which is unique
within one export; the script asserts that before writing.

Requires PROJECT_ID and WORK_DATASET in the environment, like the other steps that talk to
BigQuery.

Input:  ${WORK_DATASET}.episodes_staged
Output:
  --out  parquet, one row per included episode
"""
import argparse
import os
import time
import pandas as pd
from google.cloud import bigquery

parser = argparse.ArgumentParser(
    description="Export of the stage and year of every included episode.")
parser.add_argument("--out", required=True, help="output parquet")
args = parser.parse_args()

OUT = args.out
PROJECT = os.environ["PROJECT_ID"]
DATASET = os.environ["WORK_DATASET"]

SQL = f"""
SELECT
  final_episode_id,
  ckm_stage,
  stage_4ab,
  EXTRACT(YEAR FROM episode_start) AS episode_year
FROM `{PROJECT}.{DATASET}.episodes_staged`
WHERE episode_included = 1
"""

print("=" * 78)
print("episode to stage and year export")
print("=" * 78)
t0 = time.time()

df = bigquery.Client(project=PROJECT).query(SQL).to_dataframe()
print(f"rows: {len(df):,}   [{time.time()-t0:.0f}s]")

n_id = df.final_episode_id.nunique()
print(f"  distinct episode ids: {n_id:,}  (MUST equal row count)")
assert n_id == len(df), "episode id is not unique - investigate before any join"
print(f"  years: {int(df.episode_year.min())} to {int(df.episode_year.max())}")
print(f"  stages: {sorted(df.ckm_stage.dropna().unique())}")
print(f"  missing stage: {int(df.ckm_stage.isna().sum())}   (expect 0)")

df.to_parquet(OUT, index=False)
print(f"\nwrote {OUT}")
print(f"wall time {(time.time()-t0)/60:.1f} min")
print("=" * 78)
