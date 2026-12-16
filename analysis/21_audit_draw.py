#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The draw of episodes for the extraction audit.

The sampling unit is the episode, because the audit also asks whether the extraction missed a
need, which is a question about the whole conversation: every extracted need of a drawn episode
comes with it. Episodes are stratified by stage (all five) and by length in three bands, the
thirds of the transcript length in characters over a random candidate pool of staged episodes
with at least one need. The answer status is a property of a need, and an episode carries
several, so it is not a stratum and enters in its natural proportion.

The draw walks the fifteen cells in rotation, taking one episode from each in turn, and stops
when the running number of needs reaches the target. Cells therefore differ by at most one
episode, and the total lands within a few needs of the target. The cell sizes of the candidate
pool are written beside the draw; their shares estimate the corpus shares and are the weights of
22_audit_evaluation.py.

Every frame is sorted on the episode before a seeded sample, so the seed acts on a fixed order
and the draw can be regenerated. The needs of an episode keep the order of the question table,
which is the order in which they were extracted.

DuckDB runs with 48 GB and spills to $TMPDIR.

Inputs:
  --questions      the --out-questions of heard/24_final_clustering.py
  --episodes       the --out of 01_episode_stage_export.py
  --conversations  the corpus the extraction read, written by heard/10b_export_corpus.py
Outputs:
  --out            parquet, one row per need of a drawn episode: stage, length band, characters,
                   episode and position on the sheet, the need with its answer, status, type and
                   cluster, and the two seeds
  --out-cells      CSV, the fifteen cells with the number of candidate episodes and their mean
                   number of needs
"""
import argparse
import os
import sys
import time

import duckdb
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description="The draw of episodes for the extraction audit.")
parser.add_argument("--questions", required=True,
                    help="--out-questions of heard/24_final_clustering.py")
parser.add_argument("--episodes", required=True, help="--out of 01_episode_stage_export.py")
parser.add_argument("--conversations", required=True,
                    help="corpus parquet written by heard/10b_export_corpus.py")
parser.add_argument("--out", required=True, help="output parquet, the drawn needs")
parser.add_argument("--out-cells", required=True, help="output CSV, the fifteen cells")
parser.add_argument("--seed", type=int, default=20261011, help="seed of the draw")
parser.add_argument("--order-seed", type=int, default=None,
                    help="seed of the episode order on the sheet (default: seed + 1)")
args = parser.parse_args()

QF = args.questions
ES = args.episodes
CONV = args.conversations
OUT = args.out
OUT_CELLS = args.out_cells
SEED = args.seed
ORDER_SEED = SEED + 1 if args.order_seed is None else args.order_seed
N_TARGET = 300             # needs, not episodes
N_CAND = 6_000             # candidate episodes for the percentiles and the cells
TMP = os.environ.get("TMPDIR", "/tmp")
t0 = time.time()

for p in (QF, ES, CONV):
    if not os.path.exists(p):
        sys.exit(f"ABORT: {p} missing.")

print("=" * 84, flush=True)
print(f"audit draw, seed {SEED}, target {N_TARGET} needs", flush=True)
print("=" * 84, flush=True)

con = duckdb.connect()
for stmt in ["SET memory_limit='48GB'", f"SET temp_directory='{TMP}'",
             "SET threads=8", "SET preserve_insertion_order=false"]:
    con.execute(stmt)

# ---------------------------------------------------------------- episodes with a stage and a need
ep = con.execute(f"""
    WITH st AS (
        SELECT final_episode_id, MIN(ckm_stage) AS ckm_stage
        FROM read_parquet('{ES}')
        WHERE ckm_stage IN ('Stage_0','Stage_1','Stage_2','Stage_3','Stage_4')
        GROUP BY 1)
    SELECT q.final_episode_id, st.ckm_stage, COUNT(*) AS n_q
    FROM read_parquet('{QF}') q
    JOIN st USING (final_episode_id)
    WHERE q.answer_status IS NOT NULL
    GROUP BY 1, 2""").df()
# DuckDB returns the rows in the order its threads finish, and a seeded sample picks rows by
# position: the frame is sorted before any sample.
ep = ep.sort_values("final_episode_id").reset_index(drop=True)
print(f"  episodes with a stage and at least one need: {len(ep):,}  "
      f"[{time.time()-t0:.0f}s]", flush=True)
print(f"  needs per episode: mean {ep.n_q.mean():.2f}, median {int(ep.n_q.median())}, "
      f"max {int(ep.n_q.max())}", flush=True)

# ---------------------------------------------------------------- candidate pool
cand = ep.sample(min(N_CAND, len(ep)), random_state=SEED).reset_index(drop=True)
print(f"  candidate pool: {len(cand):,} episodes  [{time.time()-t0:.0f}s]", flush=True)
con.register("want", cand[["final_episode_id"]])
got = con.execute(f"""
    SELECT c.final_episode_id, LENGTH(c.conversation_text) AS n_chars
    FROM read_parquet('{CONV}') c JOIN want USING (final_episode_id)""").df()
cand = cand.merge(got, on="final_episode_id", how="inner")
cand = cand.sort_values("final_episode_id").reset_index(drop=True)
print(f"  with a transcript: {len(cand):,}", flush=True)

# ---------------------------------------------------------------- length bands
lo, hi = np.percentile(cand.n_chars, [33.333, 66.667])
cand["length_band"] = np.where(cand.n_chars <= lo, "short",
                               np.where(cand.n_chars <= hi, "typical", "long"))
print(f"\n  length bands, characters per episode: short <= {lo:,.0f} < typical <= {hi:,.0f} "
      f"< long   (median {cand.n_chars.median():,.0f})", flush=True)

# ---------------------------------------------------------------- the fifteen cells
BANDS = ["short", "typical", "long"]
STAGES = [f"Stage_{i}" for i in range(5)]
cells = cand.groupby(["length_band", "ckm_stage"]).agg(
    available=("n_q", "size"), mean_q=("n_q", "mean")).reset_index()
full = pd.MultiIndex.from_product([BANDS, STAGES], names=["length_band", "ckm_stage"])
cells = cells.set_index(["length_band", "ckm_stage"]).reindex(full).reset_index()
cells["available"] = cells.available.fillna(0).astype(int)
print(f"\n  the 15 cells\n  {'band':<9}{'stage':<9}{'avail':>8}{'mean q':>8}", flush=True)
for r in cells.itertuples():
    print(f"  {r.length_band:<9}{r.ckm_stage:<9}{r.available:>8,}{r.mean_q:>8.2f}", flush=True)
if (cells.available < 5).any():
    sys.exit("ABORT: a cell has fewer than five candidate episodes; enlarge N_CAND.")

# ---------------------------------------------------------------- the draw, in rotation
pools = {}
for r in cells.itertuples():
    sub = cand[(cand.length_band == r.length_band) & (cand.ckm_stage == r.ckm_stage)]
    pools[(r.length_band, r.ckm_stage)] = list(sub.sample(frac=1, random_state=SEED).index)
order = [(b, s) for b in BANDS for s in STAGES]
picked, total = [], 0
while total < N_TARGET:
    progressed = False
    for key in order:
        if pools[key]:
            i = pools[key].pop()
            picked.append(i)
            total += int(cand.loc[i, "n_q"])
            progressed = True
            if total >= N_TARGET:
                break
    if not progressed:
        break
draw_ep = cand.loc[picked].copy()
print(f"\n  drawn: {len(draw_ep)} episodes carrying {int(draw_ep.n_q.sum())} needs  "
      f"(target {N_TARGET})", flush=True)

# ---------------------------------------------------------------- every need of every drawn episode
# The question table has no index column; its row order is the order of extraction. A second
# connection reads the drawn episodes with the insertion order preserved.
con2 = duckdb.connect()
con2.execute("SET preserve_insertion_order=true")
con2.execute(f"SET temp_directory='{TMP}'")
con2.register("drawn", draw_ep[["final_episode_id", "ckm_stage", "length_band", "n_chars"]])
q = con2.execute(f"""
    SELECT d.ckm_stage, d.length_band, d.n_chars, q.final_episode_id,
           q.pat_map_id, q.canonical_question, q.provider_answer, q.answer_status,
           q.question_type, q.cluster, q.rn
    FROM (SELECT *, row_number() OVER () AS rn FROM read_parquet('{QF}')) q
    JOIN drawn d USING (final_episode_id)
    WHERE q.answer_status IS NOT NULL""").df()
con2.close()

# within an episode the rows must be consecutive in the file, or row order is not extraction order
gap = q.groupby("final_episode_id").rn.agg(lambda r: r.max() - r.min() + 1 - len(r))
print(f"  episodes whose needs are not consecutive in the file: {int((gap > 0).sum())} "
      f"of {len(gap)}", flush=True)
assert len(q) == int(draw_ep.n_q.sum()), (len(q), int(draw_ep.n_q.sum()))

# the episodes in random order, so the sheet opens mixed over the cells
ep_order = draw_ep.sample(frac=1, random_state=ORDER_SEED)
ep_order["episode"] = range(1, len(ep_order) + 1)
q = q.merge(ep_order[["final_episode_id", "episode"]], on="final_episode_id")
q = q.sort_values(["episode", "rn"]).reset_index(drop=True)
q["position"] = q.groupby("episode").cumcount() + 1
q = q.drop(columns=["rn"])
q["seed"] = SEED
q["order_seed"] = ORDER_SEED
q.to_parquet(OUT, index=False)
cells.to_csv(OUT_CELLS, index=False)

print(f"""
  drawn: {len(ep_order)} episodes, {len(q)} needs
  by stage   : {ep_order.ckm_stage.value_counts().sort_index().to_dict()}
  by band    : {ep_order.length_band.value_counts().to_dict()}
  by status  : {q.answer_status.value_counts().to_dict()}   (natural proportion, not stratified)
  with an extracted answer: {int(q.provider_answer.notna().sum())} of {len(q)}
  patients: {q.pat_map_id.nunique()} distinct

  wrote {OUT}
  wrote {OUT_CELLS}
  [{time.time()-t0:.0f}s]
""", flush=True)
