#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Leak census over the extraction output.

Screens every extracted provider_answer for text taken from the few-shot examples of the
extraction prompt, and checks each match against the transcript of its own episode.

Fragments: every "provider_answer" string in the prompt source file is read at run time,
whitespace-collapsed and cut to its first 60 characters; fragments shorter than 20
characters are dropped. A record is matched against the fragments in sorted order and
counts once, for the first fragment it contains.

Verdict per match:
  COLLISION      the fragment occurs in the episode transcript (exact, or case-insensitive
                 with "has been" also accepted as "was"); the extraction is faithful
  LEAK           the fragment does not occur in the transcript
  NO TRANSCRIPT  the episode has no transcript in the corpus

Inputs:
  --prompt     the extraction prompt source file (extraction_prompt.py)
  --shard-dir  the shard directory written by 11_run_extraction.py (its --out-dir)
  --corpus     the conversation corpus read by 11_run_extraction.py (its --corpus)
Output:
  --out        CSV, one row per match: final_episode_id, fragment, verdict, answer_status,
               canonical_question, provider_answer, transcript_context

The printed denominator counts every extracted question record, including records without a
provider_answer; episodes whose extractions field does not parse as JSON are skipped. If
there is no match, the CSV is written with its header only, so that a run without matches
stays distinguishable from a run that did not happen. Message text goes to the CSV only; the
console shows episode id, verdict and answer status per match.
"""
import argparse
import glob
import json
import os
import re
import sys

import pandas as pd
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(description="Leak census over the extraction output.")
parser.add_argument("--prompt", required=True, help="extraction prompt source file")
parser.add_argument("--shard-dir", required=True,
                    help="shard directory written by 11_run_extraction.py")
parser.add_argument("--corpus", required=True,
                    help="conversation corpus read by 11_run_extraction.py")
parser.add_argument("--out", required=True, help="output CSV")
args = parser.parse_args()

PROMPT = args.prompt
SHARDS = args.shard_dir
CORPUS = args.corpus
OUT = args.out

for p in (PROMPT, SHARDS, CORPUS):
    if not os.path.exists(p):
        sys.exit(f"missing: {p}")

# ---------------------------------------------------------------- fragments from the prompt
src = open(PROMPT).read()
answers = re.findall(r'"provider_answer"\s*:\s*"([^"]{10,400})"', src)
answers = [a.replace("\\'", "'").replace('\\"', '"').strip() for a in answers]
# A whole answer is too specific to catch a partial echo, so each is cut to its first 60
# characters. Fragments under 20 characters are dropped as too generic.
frags = []
for a in answers:
    a = re.sub(r"\s+", " ", a)
    frags.append(a if len(a) <= 60 else a[:60])
frags = sorted(set(f for f in frags if len(f) >= 20))
print(f"fragments read from {os.path.basename(PROMPT)}: {len(frags)}")
for f in frags:
    print(f"   {f[:80]}")
print()

# ---------------------------------------------------------------- scan
files = sorted(glob.glob(f"{SHARDS}/shard_*.parquet"))
print(f"scanning {len(files)} shards ...", flush=True)
hits, nq = [], 0
for k, f in enumerate(files):
    df = pd.read_parquet(f, columns=["final_episode_id", "extractions"])
    for r in df.itertuples(index=False):
        try:
            exts = json.loads(r.extractions)
        except Exception:
            continue
        for e in exts:
            nq += 1
            pa = e.get("provider_answer")
            if not isinstance(pa, str):
                continue
            flat = re.sub(r"\s+", " ", pa)
            for fr in frags:
                if fr in flat:
                    hits.append({"final_episode_id": r.final_episode_id, "fragment": fr,
                                 "provider_answer": pa,
                                 "canonical_question": e.get("canonical_question"),
                                 "answer_status": e.get("answer_status")})
                    break
    if (k + 1) % 200 == 0:
        print(f"  {k+1}/{len(files)} | {nq:,} questions | {len(hits)} matches", flush=True)
print(f"\n{len(hits)} matches over {nq:,} questions "
      f"({100*len(hits)/max(nq,1):.6f} percent)\n")
if not hits:
    # Same columns, in the same order, as the CSV written after adjudication below.
    COLUMNS = ["final_episode_id", "fragment", "verdict", "answer_status",
               "canonical_question", "provider_answer", "transcript_context"]
    pd.DataFrame(columns=COLUMNS).to_csv(OUT, index=False)
    print("no matches: nothing to adjudicate.")
    print(f"wrote {OUT} (header only)")
    sys.exit(0)
h = pd.DataFrame(hits)
want = set(h.final_episode_id)

# ---------------------------------------------------------------- transcripts
print(f"reading transcripts for {len(want)} episodes ...", flush=True)
pf = pq.ParquetFile(CORPUS)
tx = {}
for i in range(pf.metadata.num_row_groups):
    g = pf.read_row_group(i, columns=["final_episode_id", "conversation_text"]).to_pandas()
    for r in g[g.final_episode_id.isin(want)].itertuples(index=False):
        tx[r.final_episode_id] = r.conversation_text
    if len(tx) == len(want):
        break
print(f"  found {len(tx)} of {len(want)}\n")

# ---------------------------------------------------------------- adjudicate
rows = []
for r in h.itertuples(index=False):
    t = tx.get(r.final_episode_id)
    flat_t = re.sub(r"\s+", " ", t) if isinstance(t, str) else None
    present = flat_t is not None and r.fragment in flat_t
    loose = flat_t is not None and re.search(
        re.escape(r.fragment).replace(r"has\ been", r"(?:has\ been|was)"), flat_t, re.I) is not None
    ctx = ""
    if flat_t:
        j = flat_t.lower().find(r.fragment.lower())
        if j >= 0:
            ctx = flat_t[max(0, j - 100): j + 160].strip()
    rows.append({"final_episode_id": r.final_episode_id, "fragment": r.fragment,
                 "verdict": ("COLLISION" if (present or loose)
                             else ("NO TRANSCRIPT" if flat_t is None else "LEAK")),
                 "answer_status": r.answer_status,
                 "canonical_question": str(r.canonical_question)[:200],
                 "provider_answer": r.provider_answer[:400],
                 "transcript_context": ctx})
a = pd.DataFrame(rows)

print("=" * 100)
for _, r in a.iterrows():
    print(f"\n{r.final_episode_id}  ->  {r.verdict}   [{r.answer_status}]")

v = a.verdict.value_counts().to_dict()
print("\n" + "=" * 100)
print(f"VERDICT: {v}")
print(f"  matches per question: {len(a)}/{nq:,} = {100*len(a)/nq:.6f}%")
leaks = int(v.get("LEAK", 0))
if leaks:
    print(f"  LEAK rate: {leaks}/{nq:,} = 1 in {nq//max(leaks,1):,} questions")
    print(f"\n  **The affected episodes are listed in {os.path.basename(OUT)}.** Their answers")
    print("  contain text that is not in their transcript, so any benchmark pair drawn from")
    print("  them carries a fabricated or contaminated reference answer.")
a.to_csv(OUT, index=False)
print(f"\nwrote {OUT}")
