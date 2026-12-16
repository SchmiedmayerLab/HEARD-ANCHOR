#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Combines the output of two runs of the pipeline on two exports of the same record system into
one corpus.

The first export supplies the episodes that start before the cut year, the second the episodes
from the cut year on; the year of an episode is the year of its start in the run's episode
export. An episode number is assigned per run, so every number is written with the number of
its run in front ("1:" or "2:") and is unique in the combined files. Rows keep the order of
their file, the first export first. The three combined files take the place of the single-run
files in every later step.
Inputs, each given twice, the first export first:
  --by-question  the question table written by 12_merge_extractions.py
  --leak-list    the list written by 15_leak_exclusion_list.py
  --episodes     the --out of analysis/01_episode_stage_export.py
  --cut-year     the first year taken from the second export
Outputs:
  --out-by-question  the combined question table
  --out-leak-list    the combined exclusion list
  --out-episodes     the combined episode export
"""
import argparse

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(description="Combine two runs into one corpus.")
parser.add_argument("--by-question", nargs=2, required=True, metavar=("FIRST", "SECOND"))
parser.add_argument("--leak-list", nargs=2, required=True, metavar=("FIRST", "SECOND"))
parser.add_argument("--episodes", nargs=2, required=True, metavar=("FIRST", "SECOND"))
parser.add_argument("--cut-year", type=int, required=True)
parser.add_argument("--out-by-question", required=True)
parser.add_argument("--out-leak-list", required=True)
parser.add_argument("--out-episodes", required=True)
args = parser.parse_args()


def part(run, path, kept):
    """The rows of one run's file whose episode is kept, with the run in front of the number."""
    t = pq.read_table(path).to_pandas()
    t = t[t.final_episode_id.astype(str).isin(kept)].copy()
    t["final_episode_id"] = f"{run}:" + t.final_episode_id.astype(str)
    return t


parts = {"q": [], "l": [], "e": []}
for run in (1, 2):
    ep = pq.read_table(args.episodes[run - 1]).to_pandas()
    keep = ep.episode_year < args.cut_year if run == 1 else ep.episode_year >= args.cut_year
    kept = set(ep.final_episode_id[keep].astype(str))
    parts["e"].append(part(run, args.episodes[run - 1], kept))
    parts["q"].append(part(run, args.by_question[run - 1], kept))
    parts["l"].append(part(run, args.leak_list[run - 1], kept))
    print(f"  export {run}: episodes {len(ep):,}, kept {len(parts['e'][-1]):,}; "
          f"question rows kept {len(parts['q'][-1]):,}; excluded episodes kept "
          f"{len(parts['l'][-1]):,}")
for key, out in (("q", args.out_by_question), ("l", args.out_leak_list),
                 ("e", args.out_episodes)):
    d = pd.concat(parts[key], ignore_index=True)
    pq.write_table(pa.Table.from_pandas(d, preserve_index=False), out)
    print(f"  wrote {out}: {len(d):,} rows, {d.final_episode_id.nunique():,} episodes")
