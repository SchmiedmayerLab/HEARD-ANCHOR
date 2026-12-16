#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Summary of the min_cluster_size sweep, the table the choice is made on.

Collates every sweep_stats_mcs<value>.json written by 21_cluster_sweep.py into one table: the
value and its share of the unique questions, cluster count, noise, largest and median cluster,
mean persistence and run time, with the step-to-step change in cluster count, noise share and
largest cluster.

A falling noise share is not good in itself: past a point it means that distinct themes are
being absorbed into one large cluster rather than that structure was found. A step at which
the noise share falls by more than five points while the largest cluster more than doubles is
marked as a merge pattern. The table does not decide; the next step is the reading of sampled
questions per cluster at the shortlisted values.

Standard library only.

Input:
  --sweep-dir  the --out-dir of 21_cluster_sweep.py
"""
import argparse
import glob, json
import os

parser = argparse.ArgumentParser(description="Summary of the min_cluster_size sweep.")
parser.add_argument("--sweep-dir", required=True, help="--out-dir of 21_cluster_sweep.py")
args = parser.parse_args()

files = sorted(glob.glob(f"{args.sweep_dir}/sweep_stats_mcs*.json"),
               key=lambda p: int(os.path.basename(p)[len("sweep_stats_mcs"):-len(".json")]))
if not files:
    raise SystemExit("no sweep_stats_mcs*.json yet - is the sweep still running?")

rows = [json.load(open(f)) for f in files]
n = rows[0]["n_points"]

print("=" * 96)
print(f"HDBSCAN sweep summary over {n:,} unique questions")
print("=" * 96)
print(f"{'MCS':>8} {'%uniq':>7} {'clusters':>9} {'noise':>12} {'noise%':>8} "
      f"{'largest':>11} {'larg%':>7} {'median':>9} {'persist':>8} {'min':>6}")
prev = None
for r in rows:
    print(f"{r['min_cluster_size']:>8,} {100*r['min_cluster_size']/n:>6.3f}% "
          f"{r['n_clusters']:>9} {r['noise']:>12,} {r['noise_pct']:>7.1f}% "
          f"{r['largest_cluster']:>11,} {r['largest_pct']:>6.1f}% {r['median_cluster']:>9,} "
          f"{r['persistence_mean']:>8.3f} {r['runtime_min']:>6.1f}")
    if prev:
        d_noise = r["noise_pct"] - prev["noise_pct"]
        f_large = r["largest_cluster"] / max(prev["largest_cluster"], 1)
        flag = "  <-- MEGA-MERGE PATTERN" if (d_noise < -5 and f_large > 2) else ""
        print(f"{'':>8} {'step:':>7} {r['n_clusters']-prev['n_clusters']:>+9} "
              f"{'':>12} {d_noise:>+7.1f}% {'':>11} x{f_large:>5.2f}{flag}")
    prev = r

print("\n--- WHAT TO LOOK FOR ---")
print("  * a plateau in cluster count and noise share = a stable regime, not a knife edge")
print("  * a sudden noise collapse together with a jump in the largest cluster = mega-merge,")
print("    i.e. distinct themes being absorbed rather than structure being discovered")
print("  * the decision is NOT automatic: the next step is a coherence inspection of sample")
print("    questions per cluster at the shortlisted settings (23_cluster_inspection.py).")
print("=" * 96)
