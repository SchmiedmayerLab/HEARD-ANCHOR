#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The cross-section's counts on 114 themes: the two GLP-1 clusters of this map (14 and 15) read as
one, beside the 115 clusters of the map.

Per-need shares assign each need to the stage of its episode, and are rounded to three decimals of
a percent before they are ranked or summed. The script reports, on 115 clusters and on 114 themes:

  the median theme's share of all clustered needs
  blood-pressure monitoring: its rank and share at stage 0 and stage 4, the share from the
  unrounded value
  the themes whose share rises by more than half a percentage point from stage 0 to stage 4, and
  those that fall by more, with their combined share at both stages

The merged theme's counts are the sum of the two clusters' counts per stage, so every share is
formed from summed counts. Clusters are addressed by the names in the family file of this study.
The 114-theme table is written as CSV, one row per theme with its name, needs, family, the share
of each stage's clustered needs, delta_0_to_4 and ratio_4_over_0, the merged theme under the name
"GLP-1 receptor agonists".

Inputs:
  --questions  the --out-questions of heard/24_final_clustering.py
  --episodes   the --out of 01_episode_stage_export.py
  --families   the manual family assignment (heard/examples/cluster_families.csv shows the format)
Output:
  --out        CSV, the 114-theme table
"""
import argparse
import os
import sys
import time

import duckdb
import pandas as pd

parser = argparse.ArgumentParser(
    description="The cross-section's counts on 114 themes.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--out", required=True, help="output CSV, the 114-theme table")
args = parser.parse_args()

QF = args.questions
ES = args.episodes
FAM = args.families
OUT = args.out
TMP = os.environ.get("TMPDIR", "/tmp")
BP = "Blood-pressure monitoring"
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
GLP_NAME = "GLP-1 receptor agonists"           # the merged theme's name in the written table

t0 = time.time()
def step(m): print(f"\n  [{time.time()-t0:5.0f}s] {m}", flush=True)

for p in (QF, ES, FAM):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
for s in ["SET memory_limit='48GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)
fam = pd.read_csv(FAM)[["cluster", "name", "family"]]
fam114 = fam[fam.cluster != 15].copy()
fam114.loc[fam114.cluster == 14, "name"] = "GLP-1 (both clusters)"

print("=" * 96)
print("the cross-section on 114 themes")
print("=" * 96)

# ------------------------------------------------------------------ episode stages
step("step 1/3: episode stages")
con.execute(f"""
    CREATE TABLE st AS
    SELECT final_episode_id,
           MIN(ckm_stage) AS ckm_stage, MIN(episode_year) AS episode_year
    FROM read_parquet('{ES}')
    WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1
""")

# ------------------------------------------------------------------ per-need shares
step("step 2/3: per-need shares by stage, 115 and 114")
pn = con.execute(f"""
    SELECT st.ckm_stage AS stage, q.cluster, COUNT(*) AS n
    FROM (SELECT final_episode_id, cluster FROM read_parquet('{QF}') WHERE cluster >= 0) q
    JOIN st USING (final_episode_id) GROUP BY 1, 2
""").df()


def table(pn, famx, merge):
    d = pn.copy()
    if merge:
        d["cluster"] = d.cluster.replace({15: 14})
        d = d.groupby(["stage", "cluster"], as_index=False).n.sum()
    cs = d.pivot(index="cluster", columns="stage", values="n").fillna(0)
    exact = 100 * cs / cs.sum()
    t = exact.round(3)
    t.insert(0, "n_needs", cs.sum(axis=1))
    t["delta"] = (t["Stage_4"] - t["Stage_0"]).round(3)
    t["exact_0"], t["exact_4"] = exact["Stage_0"], exact["Stage_4"]
    t = t.join(famx.set_index("cluster")[["name"]])
    return t


def part1(t):
    tot = t.n_needs.sum()
    med = float((100 * t.n_needs / tot).median())
    r = {"n": len(t), "median_share": med}
    b = t[t.name == BP].iloc[0]
    for s in ("Stage_0", "Stage_4"):
        r[f"bp_rank_{s[-1]}"] = int((t[s] > b[s]).sum()) + 1
        r[f"bp_share_{s[-1]}"] = float(b[f"exact_{s[-1]}"])
    w, l = t[t.delta > 0.5], t[t.delta < -0.5]
    r.update({"n_win": len(w), "win0": float(w.Stage_0.sum()), "win4": float(w.Stage_4.sum()),
              "n_los": len(l), "los0": float(l.Stage_0.sum()), "los4": float(l.Stage_4.sum()),
              "winners": list(w.sort_values("delta", ascending=False).name),
              "losers": list(l.sort_values("delta").name)})
    return r


t115, t114 = table(pn, fam, False), table(pn, fam114, True)
a, b = part1(t115), part1(t114)

# ------------------------------------------------------------------ results
step("step 3/3: results")
print(f"\n  ==== the cross-section on 114 themes (per-need shares, episode stage) ====")
print(f"  {'':<48}{'115 clusters':>16}{'114 themes':>14}")
print(f"  {'median theme share of clustered needs':<48}"
      f"{a['median_share']:>15.3f}%{b['median_share']:>13.3f}%")
print(f"  {'blood-pressure monitoring, rank at Stage 0':<48}"
      f"{a['bp_rank_0']:>9} of {a['n']}{b['bp_rank_0']:>7} of {b['n']}")
print(f"  {'blood-pressure monitoring, rank at Stage 4':<48}"
      f"{a['bp_rank_4']:>9} of {a['n']}{b['bp_rank_4']:>7} of {b['n']}")
print(f"  {'    its share at Stage 0 / Stage 4':<48}{a['bp_share_0']:>7.2f} / {a['bp_share_4']:.2f}%"
      f"{b['bp_share_0']:>6.2f} / {b['bp_share_4']:.2f}%   {'unchanged' if (a['bp_share_0'], a['bp_share_4']) == (b['bp_share_0'], b['bp_share_4']) else '*** CHANGED ***'}")
print(f"  {'winners > +0.5 pp, combined share 0 -> 4':<48}"
      f"{a['n_win']:>4}: {a['win0']:.1f} -> {a['win4']:.1f}%"
      f"{b['n_win']:>4}: {b['win0']:.1f} -> {b['win4']:.1f}%")
print(f"  {'losers < -0.5 pp, combined share 0 -> 4':<48}{a['n_los']:>4}: {a['los0']:.1f} -> {a['los4']:.1f}%"
      f"{b['n_los']:>4}: {b['los0']:.1f} -> {b['los4']:.1f}%")
print(f"    winners added under 114: {[w for w in b['winners'] if w not in a['winners']]}")
print(f"    losers identical under 114: {a['losers'] == b['losers']}"
      f"   (combined shares {a['los0']:.3f} -> {a['los4']:.3f} against {b['los0']:.3f} -> {b['los4']:.3f})")
g = t114.loc[14]
print(f"    GLP-1 (both clusters): {g.Stage_0:.3f}% at Stage 0, {g.Stage_4:.3f}% at Stage 4, delta {g.delta:+.3f} pp")

# ------------------------------------------------------------------ the 114-theme table
f114 = fam114.copy()
f114.loc[f114.cluster == 14, "name"] = GLP_NAME
d = pn.assign(cluster=pn.cluster.replace({15: 14})).merge(f114, on="cluster")
cs = (d.pivot_table(index="name", columns="stage", values="n", aggfunc="sum").fillna(0)
      .reindex(columns=STAGES))
t = (100 * cs / cs.sum()).round(3)
t.insert(0, "n_questions", cs.sum(axis=1).astype(int))
t["family"] = t.index.map(f114.set_index("name").family)
t["delta_0_to_4"] = (t["Stage_4"] - t["Stage_0"]).round(3)
t["ratio_4_over_0"] = (t["Stage_4"] / t["Stage_0"]).round(3)
t.sort_values("delta_0_to_4").to_csv(OUT)
print(f"\n  wrote {OUT}: {len(t)} themes; clustered needs {int(t.n_questions.sum()):,}")
