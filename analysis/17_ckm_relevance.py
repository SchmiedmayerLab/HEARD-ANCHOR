#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
How much of what patients write concerns CKM: the CKM relevance of every theme, and its share of
clustered needs per stage.

THE RULE, fixed before any theme was counted. A theme is CKM core when it is about the conditions
of the CKM definition (hypertension, diabetes and prediabetes, dyslipidaemia, obesity and weight,
chronic kidney disease, cardiovascular disease) or about their specific medicines, measurements
and tests; CKM possible when it can concern CKM but is not specific to it; not CKM otherwise. A
theme is contested when its content clearly spans a CKM and a non-CKM meaning; the contested
themes are named with the direction they move in the sensitivity. The assignment is the lists
below, by theme number; the Supplement carries the reason per theme.

Counted on the clustered needs, noise excluded, on 114 themes (the two GLP-1 clusters of this map
read as one):
  PART 1  the full table, every cluster and theme: family, alternative family, clinically or
          function-defined, CKM relevance, contested direction, needs, share overall and per stage
          (each need at its episode's stage)
  PART 2  the CKM share: core, core + possible, and the ends of the contested assignments
          (minimum: contested core to possible, contested possible to not; maximum: contested not
          to possible), per need and per patient-year (the mean of each panel year's shares, the
          year at its lowest stage); for comparison the ACCESS-to-care family and the five
          logistical themes
  PART 3  where the CKM share is highest, and whether most needs at every stage are not CKM

DuckDB runs with 48 GB and spills to $TMPDIR.

Inputs:
  --questions  the --out-questions of heard/24_final_clustering.py
  --episodes   the --out of 01_episode_stage_export.py
  --families   the manual family assignment (heard/examples/cluster_families.csv shows the format)
  --evidence   the --out-csv of heard/27_cluster_evidence.py, for clinically against function-defined
Output:
  --out           CSV, the table of PART 1
  --out-readings  CSV, the five readings of PART 2 per need, one row each with the stages and all
"""
import argparse
import os
import sys

import duckdb
import pandas as pd

parser = argparse.ArgumentParser(
    description="The CKM relevance of the themes and its share per stage.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--families", required=True, help="manual family assignment (CSV)")
parser.add_argument("--evidence", required=True, help="--out-csv of heard/27_cluster_evidence.py")
parser.add_argument("--out", required=True, help="output CSV, the table of PART 1")
parser.add_argument("--out-readings", required=True,
                    help="output CSV, the five readings of PART 2 per need")
args = parser.parse_args()

QF, ES = args.questions, args.episodes
FAM = args.families
EVD = args.evidence
OUT = args.out
OUT_READINGS = args.out_readings
TMP = os.environ.get("TMPDIR", "/tmp")
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
CORE = [14, 17, 20, 21, 28, 31, 36, 42, 47, 50, 54, 55]
POSSIBLE = [11, 22, 29, 30, 35, 53, 88, 90, 92, 93, 95, 96, 101]
CONTESTED_DOWN = {17: "possible", 28: "possible", 29: "not", 30: "not", 92: "not", 96: "not"}
CONTESTED_UP = [2, 4, 8, 9, 18, 40, 41, 49, 73, 83, 85, 86, 89]
LOGISTICAL = [99, 95, 92, 106, 88]
GLP = {15: 14}

for p in (QF, ES, FAM, EVD):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")
con = duckdb.connect()
for s in ["SET memory_limit='48GB'", f"SET temp_directory='{TMP}'", "SET threads=8",
          "SET preserve_insertion_order=false", "SET enable_progress_bar=false"]:
    con.execute(s)
fam = pd.read_csv(FAM)[["cluster", "name", "family", "family_alt"]]
evd = pd.read_csv(EVD)[["cluster", "borderline"]]
CLINICALLY_DEFINED = evd[evd.borderline == "YES"].cluster.tolist()
print("=" * 100)
print("the CKM relevance of the themes and its share per stage")
print("=" * 100)
con.execute(f"""CREATE TABLE st AS
    SELECT final_episode_id, MIN(ckm_stage) AS stage, MIN(episode_year) AS yr
    FROM read_parquet('{ES}') WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
    GROUP BY 1""")
con.execute(f"""CREATE TABLE j AS SELECT q.pat_map_id, st.yr, st.stage AS ep_stage, q.cluster
    FROM (SELECT final_episode_id, pat_map_id, cluster FROM read_parquet('{QF}')) q
    JOIN st USING (final_episode_id)""")
n115 = con.execute("SELECT cluster, ep_stage AS stage, COUNT(*) AS n FROM j WHERE cluster >= 0 GROUP BY 1, 2").df()
tot = int(n115.n.sum())
cls = {c: "core" for c in CORE} | {c: "possible" for c in POSSIBLE}
n115["theme"] = n115.cluster.replace(GLP)
piv = n115.pivot_table(index="cluster", columns="stage", values="n", aggfunc="sum").fillna(0).reindex(columns=STAGES)
st_tot = piv.sum()
rows = []
for c in piv.index:
    f = fam[fam.cluster == c].iloc[0]
    th = GLP.get(c, c)
    rows.append({"cluster": c, "theme": th, "name": f["name"], "family": f.family, "family_alt": f.family_alt if isinstance(f.family_alt, str) else "",
                 "defined_by": "clinical" if c in CLINICALLY_DEFINED else "function", "clinical_anchor": "yes" if c in CLINICALLY_DEFINED else "no",
                 "ckm_class": cls.get(th, "not"), "contested": CONTESTED_DOWN.get(th, "possible" if th in CONTESTED_UP else ""),
                 "needs": int(piv.loc[c].sum()), "share": 100 * piv.loc[c].sum() / tot,
                 **{f"share_{s[-1]}": 100 * piv.loc[c, s] / st_tot[s] for s in STAGES}})
T = pd.DataFrame(rows).sort_values("cluster")
T.to_csv(OUT, index=False)
print(f"\n  PART 1 - wrote {OUT}: {len(T)} clusters. "
      f"The 114 themes (GLP-1 summed), share % of clustered needs:")
T114 = T.groupby("theme").agg(name=("name", "first"), family=("family", "first"), defined_by=("defined_by", "first"),
                              ckm_class=("ckm_class", "first"), contested=("contested", "first"), needs=("needs", "sum"),
                              share=("share", "sum"), **{f"share_{s[-1]}": (f"share_{s[-1]}", "sum") for s in STAGES})
T114.loc[14, "name"] = "GLP-1 receptor agonists"
print(f"  {'id':>4} {'theme':<42}{'family':<30}{'def':<9}{'class':<9}{'cont.':<9}{'needs':>10}{'all':>7}" + "".join(f"{'S' + s[-1]:>7}" for s in STAGES))
for th, r in T114.iterrows():
    print(f"  {th:>4} {r['name'][:41]:<42}{r.family[:29]:<30}{r.defined_by:<9}{r.ckm_class:<9}{r.contested:<9}{r.needs:>10,}{r.share:>7.2f}"
          + "".join(f"{r[f'share_{s[-1]}']:>7.2f}" for s in STAGES))
g = T[T.cluster.isin([14, 15])]
print("  the two GLP-1 clusters on 115: " + "; ".join(f"{r['name']} {r.needs:,} ({r.share:.2f} %)" for _, r in g.iterrows()))

minimum = dict(cls)
for c, v in CONTESTED_DOWN.items():
    if v == "not":
        minimum.pop(c, None)
    else:
        minimum[c] = v
maximum = dict(cls) | {c: "possible" for c in CONTESTED_UP}
step_cls = {"assigned": cls, "minimum": minimum, "maximum": maximum}

def shares_need(mapping):
    t = n115.assign(k=n115.theme.map(mapping).fillna("not")).groupby(["stage", "k"]).n.sum().unstack(fill_value=0)
    t = 100 * t.div(t.sum(axis=1), axis=0)
    allrow = n115.assign(k=n115.theme.map(mapping).fillna("not")).groupby("k").n.sum()
    t.loc["all"] = 100 * allrow / allrow.sum()
    return t.reindex(columns=["core", "possible", "not"]).fillna(0)


def shares_py(mapping):
    m = pd.DataFrame({"theme": list(mapping), "k": list(mapping.values())})
    con.execute("DROP TABLE IF EXISTS kmap")
    con.register("kmap_df", m)
    con.execute("CREATE TABLE kmap AS SELECT * FROM kmap_df")
    d = con.execute("""
        WITH y AS (SELECT pat_map_id, yr, MIN(ep_stage) AS stage FROM j GROUP BY 1, 2),
             c AS (SELECT j.pat_map_id, j.yr, COALESCE(k.k, 'not') AS k, COUNT(*) AS n
                   FROM j LEFT JOIN kmap k ON k.theme = CASE WHEN j.cluster = 15 THEN 14 ELSE j.cluster END
                   WHERE j.cluster >= 0 GROUP BY 1, 2, 3),
             t AS (SELECT pat_map_id, yr, SUM(n) AS n FROM c GROUP BY 1, 2)
        SELECT y.stage, c.k, SUM(c.n * 1.0 / t.n) AS s
        FROM c JOIN t USING (pat_map_id, yr) JOIN y USING (pat_map_id, yr) GROUP BY 1, 2""").df()
    npy = con.execute("""WITH y AS (SELECT pat_map_id, yr, MIN(ep_stage) AS stage FROM j WHERE cluster >= 0 GROUP BY 1, 2)
                         SELECT stage, COUNT(*) AS n FROM y GROUP BY 1""").df().set_index("stage").n
    t = d.pivot(index="stage", columns="k", values="s").fillna(0).div(npy, axis=0) * 100
    t.loc["all"] = (d.groupby("k").s.sum() / npy.sum() * 100)
    return t.reindex(columns=["core", "possible", "not"]).fillna(0), npy


print("\n  PART 2 - the CKM share of clustered needs, %")
res = {}
for lab, mp in step_cls.items():
    a = shares_need(mp)
    b, npy = shares_py(mp)
    res[lab] = (a, b)
    print(f"\n  {lab.upper()} (core {sum(v == 'core' for v in mp.values())} themes, possible {sum(v == 'possible' for v in mp.values())})")
    print(f"  {'':<10}{'per need: core':>16}{'core+possible':>15}{'not':>8}{'   per patient-year: core':>28}{'core+possible':>15}{'not':>8}")
    for s in STAGES + ["all"]:
        print(f"  {s:<10}{a.loc[s, 'core']:>16.2f}{a.loc[s, 'core'] + a.loc[s, 'possible']:>15.2f}{a.loc[s, 'not']:>8.2f}"
              f"{b.loc[s, 'core']:>28.2f}{b.loc[s, 'core'] + b.loc[s, 'possible']:>15.2f}{b.loc[s, 'not']:>8.2f}")
print(f"\n  panel patient-years with a clustered need, per stage: " + ", ".join(f"{s[-1]} {int(npy[s]):,}" for s in STAGES))

acc = fam[fam.family == "ACCESS to care"].cluster.tolist()
print(f"\n  for comparison, % of clustered needs per stage 0 / 1 / 2 / 3 / 4 / all")
for lab, ids in ((f"ACCESS to care family ({len(acc)} clusters)", acc),
                 ("the five logistical themes", LOGISTICAL)):
    x = n115[n115.cluster.isin(ids)].groupby("stage").n.sum()
    print(f"  {lab:<40}" + "".join(f"{100 * x.get(s, 0) / st_tot[s]:>8.2f}" for s in STAGES) + f"{100 * x.sum() / tot:>8.2f}")

readings = {"core, as assigned": res["assigned"][0]["core"],
            "core + possible, as assigned": (res["assigned"][0]["core"]
                                            + res["assigned"][0]["possible"]),
            "core, minimum": res["minimum"][0]["core"],
            "core + possible, minimum": res["minimum"][0]["core"] + res["minimum"][0]["possible"],
            "core + possible, maximum": (res["maximum"][0]["core"]
                                        + res["maximum"][0]["possible"])}
pd.DataFrame(readings).T.reindex(columns=STAGES + ["all"]).rename_axis("reading") \
    .to_csv(OUT_READINGS)
print(f"\n  wrote {OUT_READINGS}")

print("\n  PART 3")
for lab, (a, b) in res.items():
    lenient = a["core"] + a["possible"]
    top = lenient.drop("all").idxmax()
    print(f"  {lab:<9} per need: core+possible highest at {top} ({lenient[top]:.1f} %); core alone highest at "
          f"{a['core'].drop('all').idxmax()} ({a['core'].drop('all').max():.1f} %); not CKM above 50 % at every stage: "
          f"{'yes' if (a['not'].drop('all') > 50).all() else 'NO'} (lowest {a['not'].drop('all').min():.1f} %)")
