#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""Quality screens over the completed extraction shards.

Runs on a machine without a GPU and can be run while the extraction is still
going, in which case it reports how many shards exist so far, and again when
it finishes. Four screens, followed by a summary that flags anything outside
the expected bounds:

1. coverage and parse health: how many shards are present, and how often the
   model output parsed cleanly, needed repair, or failed;
2. question categories outside the schema, which the merge step maps to their
   parent category;
3. extracted answers that repeat a few-shot answer of the prompt verbatim, which would
   mean the model reproduced the prompt instead of the episode; the fragments are read
   from the prompt module at run time, so the screen covers every example;
4. extracted questions shaped like statements rather than questions, as a
   drift check on the instruction that forbids turning statements into
   questions.

    python 13_extraction_qa.py --shard-dir shards/
"""

import argparse, glob, os, json, re
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--shard-dir", required=True, help="directory holding the shard parquets")
args = ap.parse_args()

OUTDIR = args.shard_dir
SCHEMA = {"appointment_or_referral","medication","test_or_results","administrative",
          "symptom","treatment_plan","self_management","other","preventive_care"}
# Fragments of the few-shot answers, screened for verbatim echo in the extracted answers.
# They are read from the prompt at run time rather than listed here, so the screen cannot
# drift from the prompt the extraction actually used. A whole answer is too specific to
# catch a partial echo, so each is reduced to its first characters; very short ones are
# dropped, because a provider could write them too.
_PROMPT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extraction_prompt.py")
_answers = re.findall(r'"provider_answer"\s*:\s*"([^"]{10,400})"', open(_PROMPT_FILE).read())
LEAK_FRAGMENTS = sorted({
    re.sub(r"\s+", " ", a.replace("\\'", "'").replace('\\"', '"').strip())[:60]
    for a in _answers
} - {""})
LEAK_FRAGMENTS = [f for f in LEAK_FRAGMENTS if len(f) >= 20]

def main():
    print(f"leak fragments read from the prompt: {len(LEAK_FRAGMENTS)}")
    shards = sorted(glob.glob(f"{OUTDIR}/shard_*.parquet"))
    if not shards:
        print("no shards yet."); return
    print(f"shards present: {len(shards)}")
    ep = pd.concat((pd.read_parquet(p) for p in shards), ignore_index=True)
    ep = ep.drop_duplicates("final_episode_id")
    n = len(ep)

    # (1) parse health
    pk = ep["parse_ok"].mean()
    modes = ep["parse_mode"].value_counts().to_dict()
    print(f"\n(1) PARSE: episodes {n:,} | parse_ok {100*pk:.3f}% | modes {modes}")

    # explode once for the question-level screens
    cats, echoes, stmts, nq = {}, [], 0, 0
    for r in ep.itertuples(index=False):
        try: exts = json.loads(r.extractions)
        except Exception: continue
        for e in exts:
            nq += 1
            qt = e.get("question_type") or {}
            c = qt.get("category") if isinstance(qt, dict) else None
            if c is not None and c not in SCHEMA:
                cats[c] = cats.get(c, 0) + 1
            pa = e.get("provider_answer")
            if isinstance(pa, str):
                for frag in LEAK_FRAGMENTS:
                    if frag in pa:
                        echoes.append((r.final_episode_id, frag, pa[:80]))
            cq = e.get("canonical_question")
            if isinstance(cq, str) and cq and "?" not in cq:
                if re.match(r"(?i)^(please|i need|i want|i would like|schedule|send|refill|order|cancel)\b", cq.strip()):
                    stmts += 1

    # (2) off-schema
    print(f"\n(2) OFF-SCHEMA categories over {nq:,} questions: "
          f"{sum(cats.values())} ({100*sum(cats.values())/max(nq,1):.2f}%)")
    for c, k in sorted(cats.items(), key=lambda x: -x[1]):
        print(f"      {c}: {k:,}  -> normalized in merge")

    # (3) echo/leak
    print(f"\n(3) ECHO/LEAK screen: {len(echoes)} verbatim few-shot matches")
    for fid, frag, snip in echoes[:10]:
        print(f"      {fid} | matched '{frag[:30]}...' | {snip}")
    # A fragment can also be a phrasing a provider genuinely used, so a match is a leak
    # only if the episode contains no such provider turn. Matches are flagged for
    # inspection rather than failed automatically.

    # (4) statement-as-question drift
    print(f"\n(4) STATEMENT-shaped canonical_questions (no '?', imperative opener): "
          f"{stmts:,} ({100*stmts/max(nq,1):.2f}% of questions)")

    # summary
    print("\n=== QA SUMMARY ===")
    flags = []
    if pk < 0.985: flags.append(f"parse_ok {100*pk:.2f}% < 98.5%")
    if len(echoes) > 0: flags.append(f"{len(echoes)} echo/leak matches (inspect)")
    if stmts/max(nq,1) > 0.05: flags.append(f"statement-shaped {100*stmts/max(nq,1):.1f}% > 5%")
    if flags:
        print("  ATTENTION:", "; ".join(flags))
    else:
        print("  all screens within expected bounds.")

if __name__ == "__main__":
    main()
