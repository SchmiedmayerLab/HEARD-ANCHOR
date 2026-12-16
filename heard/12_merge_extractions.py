#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""Merge the extraction shards into one table per episode and one per question.

The shards are read in order and streamed to disk in batches, so memory stays
at the size of one batch rather than the whole corpus. The shards are disjoint
by construction, so no deduplication is needed. If the corpus parquet can be
read, its row group count gives the number of shards to expect and missing
shards are reported.

Two deterministic normalisations are applied while the questions are exploded:
an answer status that contradicts the presence or absence of a provider answer
is corrected, and a question category outside the schema is mapped to its
parent category, or to "other", with the original category kept alongside.

The raw model output is not carried over; it stays in the shard parquets.

    python 12_merge_extractions.py --shard-dir shards/ --corpus conversations.parquet \
        --by-episode by_episode.parquet --by-question by_question.parquet
"""

import argparse, glob, os, json, time
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ap = argparse.ArgumentParser()
ap.add_argument("--shard-dir",  required=True, help="directory holding the shard parquets")
ap.add_argument("--corpus",     required=True, help="the corpus parquet the run was sharded on")
ap.add_argument("--by-episode", required=True, help="output parquet, one row per episode")
ap.add_argument("--by-question", required=True, help="output parquet, one row per question")
args = ap.parse_args()

OUTDIR = args.shard_dir
EP_OUT = args.by_episode
Q_OUT  = args.by_question
CORPUS = args.corpus
FLUSH_SHARDS = 25   # write a batch to disk every N shards, which bounds memory
try:
    EXPECTED_SHARDS = pq.ParquetFile(CORPUS).metadata.num_row_groups
except Exception as _e:
    EXPECTED_SHARDS = None
    print(f"[warn] could not read the row group count from {CORPUS}: {_e}")

_SCHEMA_STATUS = {"answered", "deferred", "not_answered"}
_SCHEMA_CAT = {"appointment_or_referral","medication","test_or_results","administrative",
               "symptom","treatment_plan","self_management","other","preventive_care"}
_CAT_NORM = {"referral":"appointment_or_referral","vaccines":"preventive_care",
             "procedure":"treatment_plan","procedure_or_treatment":"treatment_plan",
             "technical":"administrative"}

def norm_status(st, pa_):
    if st not in _SCHEMA_STATUS:
        st = "deferred" if pa_ is not None else "not_answered"
    if pa_ is not None and st == "not_answered":
        st = "deferred"
    elif pa_ is None and st in ("answered", "deferred"):
        st = "not_answered"
    return st

def norm_qtype(qt):
    if isinstance(qt, dict):
        c = qt.get("category")
        if c is not None and c not in _SCHEMA_CAT:
            qt = {**qt, "category": _CAT_NORM.get(c, "other"), "category_raw": c}
    return qt

def as_text(v):
    """Coerce a free-text field to a clean string. The model usually emits strings for the
    question and the answer, but occasionally a list or a dict, which would fail the parquet
    write. None stays None, a string stays a string, anything else becomes JSON text."""
    if v is None or isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)

# fixed column order so every flushed batch has an identical schema
EP_COLS = ["final_episode_id","pat_map_id","both_direction","n_questions","parse_ok","parse_mode"]
Q_COLS  = ["final_episode_id","pat_map_id","both_direction","parse_mode",
           "canonical_question","mentioned_specifics","question_type",
           "provider_answer","answer_status"]

if __name__ == "__main__":
    t0 = time.time()
    shards = sorted(glob.glob(f"{OUTDIR}/shard_*.parquet"))
    print(f"shards found: {len(shards)}" + (f" / {EXPECTED_SHARDS}" if EXPECTED_SHARDS else ""), flush=True)
    if EXPECTED_SHARDS and len(shards) < EXPECTED_SHARDS:
        have = {int(os.path.basename(p)[6:10]) for p in shards}
        missing = sorted(set(range(EXPECTED_SHARDS)) - have)
        print(f"  WARNING: {len(missing)} shards MISSING (e.g. {missing[:12]}).", flush=True)

    ep_writer = q_writer = None
    ep_buf, q_buf = [], []
    n_ep = n_q = n_status_fix = n_cat_fix = n_catchall = n_pairs = 0
    parse_ok_sum = 0
    status_counts, parse_mode_counts = {}, {}

    # Columns that must be written as strings. Stray lists or dicts are already coerced by
    # as_text at assembly; the dtype is enforced here as well so no batch can fail the write.
    Q_STR = ["pat_map_id","parse_mode","canonical_question","mentioned_specifics",
             "question_type","provider_answer","answer_status"]
    EP_STR = ["final_episode_id","pat_map_id","parse_mode"]

    def flush():
        global ep_writer, q_writer, ep_buf, q_buf
        if ep_buf:
            df = pd.concat(ep_buf, ignore_index=True)[EP_COLS]
            for c in EP_STR:
                df[c] = df[c].astype("string")
            t = pa.Table.from_pandas(df, preserve_index=False)
            if ep_writer is None: ep_writer = pq.ParquetWriter(EP_OUT, t.schema)
            ep_writer.write_table(t); ep_buf = []
        if q_buf:
            df = pd.concat(q_buf, ignore_index=True)[Q_COLS]
            for c in Q_STR:
                df[c] = df[c].astype("string")
            t = pa.Table.from_pandas(df, preserve_index=False)
            if q_writer is None: q_writer = pq.ParquetWriter(Q_OUT, t.schema)
            q_writer.write_table(t); q_buf = []

    for si, p in enumerate(shards):
        sh = pd.read_parquet(p)
        n_ep += len(sh)
        parse_ok_sum += int(sh["parse_ok"].sum())
        for k, v in sh["parse_mode"].value_counts().to_dict().items():
            parse_mode_counts[k] = parse_mode_counts.get(k, 0) + v
        ep_buf.append(sh[EP_COLS])

        qrows = []
        for r in sh.itertuples(index=False):
            try: exts = json.loads(r.extractions)
            except Exception: continue
            for e in exts:
                st, pa_ = e.get("answer_status"), as_text(e.get("provider_answer"))
                st2 = norm_status(st, pa_)
                if st2 != st: n_status_fix += 1
                qt = norm_qtype(e.get("question_type"))
                if isinstance(qt, dict) and "category_raw" in qt:
                    n_cat_fix += 1
                    if qt["category"] == "other" and qt["category_raw"] not in _CAT_NORM:
                        n_catchall += 1
                status_counts[st2] = status_counts.get(st2, 0) + 1
                if st2 == "answered" and r.both_direction == 1: n_pairs += 1
                qrows.append({"final_episode_id": r.final_episode_id, "pat_map_id": r.pat_map_id,
                    "both_direction": r.both_direction, "parse_mode": r.parse_mode,
                    "canonical_question": as_text(e.get("canonical_question")),
                    "mentioned_specifics": json.dumps(e.get("mentioned_specifics")),
                    "question_type": json.dumps(qt), "provider_answer": pa_, "answer_status": st2})
        if qrows:
            n_q += len(qrows); q_buf.append(pd.DataFrame(qrows))

        if (si + 1) % FLUSH_SHARDS == 0:
            flush()   # write the batch to disk and free it, which bounds memory
        if (si + 1) % 50 == 0:
            el = time.time() - t0
            eta = el / (si + 1) * (len(shards) - (si + 1))
            print(f"  merged {si+1}/{len(shards)} shards | episodes {n_ep:,} | questions {n_q:,} "
                  f"| {el:.0f}s elapsed, ~{eta:.0f}s left", flush=True)

    flush()
    if ep_writer: ep_writer.close()
    if q_writer: q_writer.close()

    print("\n=== extraction totals ===")
    print(f"episodes              : {n_ep:,}")
    print(f"parse_ok              : {parse_ok_sum:,}/{n_ep:,} = {100*parse_ok_sum/n_ep:.2f}%")
    print(f"parse_mode            : {parse_mode_counts}")
    print(f"extracted questions   : {n_q:,}")
    print(f"answer_status         : {status_counts}")
    print(f"  (status normalized  : {n_status_fix:,} via invariant A)")
    print(f"  (category normalized: {n_cat_fix:,} via off-schema map B; {n_catchall:,} catch-all->other)")
    print(f"BENCHMARK Q-A pairs (answered & both_direction): {n_pairs:,}")
    print(f"note: the raw model output stays in the shard parquets")
    print(f"wrote {EP_OUT}\nwrote {Q_OUT}")
    print(f"total wall time: {time.time()-t0:.0f}s | peak memory bounded to ~{FLUSH_SHARDS} shards")
