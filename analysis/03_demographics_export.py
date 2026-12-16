#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Export of the two patient attributes the analyses need: birth date and sex.

One row per patient from cohort_base (written by anchor/01_cohort_base.sql) and cohort_sex (written
by anchor/08_cohort_sex.sql). Age is deliberately not exported as a single number: a need is
written in a particular calendar year, and the age that matters is the age in that year, which the
analyses compute from the birth date. The sex column is selected and never filtered on, so its
values are reported as they appear.

Run it where BigQuery is reachable; the analyses that read the file run elsewhere. Requires
PROJECT_ID and WORK_DATASET in the environment, like the other steps that talk to BigQuery.

Output:
  --out  parquet, one row per patient: pat_map_id, birth_date, sex
"""
import argparse
import os
import sys

import pandas as pd
from google.cloud import bigquery

parser = argparse.ArgumentParser(description="Export of birth date and sex per patient.")
parser.add_argument("--out", required=True, help="output parquet")
args = parser.parse_args()

PROJECT = os.environ["PROJECT_ID"]
DS = f"{PROJECT}.{os.environ['WORK_DATASET']}"
OUT = args.out

SQL = f"""
SELECT b.pat_map_id,
       b.birth_date,
       s.sex
FROM `{DS}.cohort_base` b
LEFT JOIN `{DS}.cohort_sex` s USING (pat_map_id)
WHERE b.birth_date IS NOT NULL
"""

print("querying BigQuery ...", flush=True)
df = bigquery.Client(project=PROJECT).query(SQL).to_dataframe()
print(f"  rows           {len(df):,}")
print(f"  patients       {df.pat_map_id.nunique():,}")
print(f"  birth_date null {int(df.birth_date.isna().sum()):,}")
print(f"  sex null        {int(df.sex.isna().sum()):,}")
print(f"  sex values      {df.sex.value_counts(dropna=False).to_dict()}")

if df.pat_map_id.duplicated().any():
    n = int(df.pat_map_id.duplicated().sum())
    sys.exit(f"ABORT: {n:,} duplicate pat_map_id - the join fanned out and the analyses "
             f"would double-count those patients.")

df.to_parquet(OUT, index=False)
print(f"\nwrote {OUT}")
