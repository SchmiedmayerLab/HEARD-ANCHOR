#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The questions of the clustering base by episode year: up to 2019 and from 2020.

THE BASE. The question table of heard/24_final_clustering.py holds every question record,
including those whose canonical text is missing or blank. The base is taken with the rule that
drops them - canonical text missing or blank after trimming - and, as a cross-check, with the
cluster label: records whose text never reached the clustering carry cluster = -2. Both are
counted; clustered and noise records stay in the base either way.

THE STOPS. Every question must find exactly one episode in the episode export on final_episode_id:
the run stops if the export repeats an episode or if any question finds no episode.

Inputs:
  --questions  the --out-questions of heard/24_final_clustering.py
  --episodes   the --out of 01_episode_stage_export.py
"""
import argparse
import os
import sys

import duckdb

parser = argparse.ArgumentParser(
    description="The questions of the clustering base by episode year.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
args = parser.parse_args()

QF = args.questions
ES = args.episodes
for p in (QF, ES):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
con.execute("SET threads=8")
print("=" * 84)
print("questions of the clustering base by episode year")
print("=" * 84)

dup = con.execute(f"""SELECT COUNT(*) - COUNT(DISTINCT final_episode_id)
                      FROM read_parquet('{ES}')""").fetchone()[0]
print(f"  episode table: repeated episodes {dup:,}")
if dup:
    sys.exit("  *** STOP: an episode key appears more than once, so a question could match twice. ***")

con.execute(f"""
    CREATE TABLE q AS
    SELECT final_episode_id, cluster,
           (canonical_question IS NULL OR TRIM(CAST(canonical_question AS VARCHAR)) = '') AS empty
    FROM read_parquet('{QF}')
""")
con.execute(f"""
    CREATE TABLE qj AS
    SELECT q.*, e.episode_year FROM q
    LEFT JOIN (SELECT final_episode_id, episode_year FROM read_parquet('{ES}')) e
      USING (final_episode_id)
""")
n, n_nomatch = con.execute("SELECT COUNT(*), COUNT(*) FILTER (WHERE episode_year IS NULL) FROM qj").fetchone()
n_q = con.execute("SELECT COUNT(*) FROM q").fetchone()[0]
print(f"  question records {n_q:,}; after the join {n:,}; without an episode {n_nomatch:,}")
if n != n_q:
    sys.exit("  *** STOP: the join changed the number of records - an episode matched twice. ***")
if n_nomatch:
    sys.exit("  *** STOP: some questions find no episode. ***")

r = con.execute("""
    SELECT COUNT(*) AS records,
           COUNT(*) FILTER (WHERE empty) AS empty,
           COUNT(*) FILTER (WHERE cluster = -2) AS minus2,
           COUNT(*) FILTER (WHERE (cluster = -2) <> empty) AS rule_vs_label,
           COUNT(*) FILTER (WHERE cluster >= 0 AND NOT empty) AS clustered,
           COUNT(*) FILTER (WHERE cluster = -1 AND NOT empty) AS noise
    FROM qj""").df().iloc[0]
print(f"\n  {'':<46}{'counted':>14}")
print(f"  {'question records':<46}{int(r.records):>14,}")
print(f"  {'empty by the rule (text missing or blank)':<46}{int(r['empty']):>14,}")
print(f"  {'cluster = -2':<46}{int(r.minus2):>14,}")
print(f"  {'records where the rule and the label disagree':<46}{int(r.rule_vs_label):>14,}")
print(f"  {'base: clustered + noise':<46}{int(r.clustered) + int(r.noise):>14,}   "
      f"clustered {int(r.clustered):,}, noise {int(r.noise):,}")

t = con.execute("""
    SELECT CASE WHEN episode_year <= 2019 THEN 'up_to_2019' ELSE 'from_2020' END AS period,
           COUNT(*) FILTER (WHERE NOT empty) AS base_rule,
           COUNT(*) FILTER (WHERE cluster <> -2) AS base_label,
           COUNT(*) AS all_records
    FROM qj GROUP BY 1 ORDER BY 1 DESC""").df()
print(f"\n  {'period':<12}{'base (rule)':>18}{'base (label)':>15}{'all records':>14}")
for x in t.itertuples():
    print(f"  {x.period:<12}{x.base_rule:>18,}{x.base_label:>15,}{x.all_records:>14,}")

print(f"\n  {'the base by period':<46}{'counted':>14}")
for period in ("up_to_2019", "from_2020"):
    got = int(t[t.period == period].base_rule.sum())
    print(f"  {period.replace('_', ' '):<46}{got:>14,}")
tot = int(t.base_rule.sum())
print(f"  {'together':<46}{tot:>14,}")
