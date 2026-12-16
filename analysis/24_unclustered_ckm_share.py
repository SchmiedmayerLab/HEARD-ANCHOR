#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
How much of the needs outside any cluster concerns CKM, and with it the core CKM share of all
needs.
The clustered needs are classified by theme in 17_ckm_relevance.py. For the needs in no cluster,
a simple random sample is drawn without replacement (400 needs, seed 20261015) from the needs
with cluster -1 and a canonical text, and every sampled need is classified under the rule of
17_ckm_relevance.py applied to the single need: core, possible or none, with the other class
recorded where the text supports two.
  draw  draws the sample and writes its map: sample number, file row and episode, no text. An
        existing map is kept if it is the same draw and never overwritten by a different one.
  show  prints the sampled needs FIRST to LAST for reading, the canonical need and its mentioned
        specifics, with e-mail addresses, links, phone numbers and runs of six or more digits
        masked. Writes nothing.
  eval  reads the classifications, one row per sample number with the columns sample_no, class
        and borderline_to, and prints core and core plus possible as shares of the sample with
        Wilson 95 % intervals: as classified, strict (every borderline need takes the lower of
        its two classes) and lenient (the higher). Each share is combined with the clustered
        needs' share into the share of all needs,
          (clustered needs x clustered share + unclustered needs x sample share) / all needs,
        the interval carried through the same formula, so it reflects the sample only.
Inputs:
  --questions    the --out-questions of heard/24_final_clustering.py (draw, show)
  --map          the sample map (written by draw, read by show)
  --classes      the classifications, CSV (eval)
  --relevance    the table written by 17_ckm_relevance.py, its --out (eval)
  --unclustered  the number of unclustered needs, as printed by draw (eval)
Output:
  --out          CSV, one row per reading and quantity (eval)
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np
import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq

parser = argparse.ArgumentParser(description="The CKM share of the needs outside any cluster.")
sub = parser.add_subparsers(dest="mode", required=True)
a = sub.add_parser("draw")
a.add_argument("--questions", required=True,
               help="--out-questions of heard/24_final_clustering.py")
a.add_argument("--map", required=True, help="sample map to write (CSV)")
a = sub.add_parser("show")
a.add_argument("first", type=int)
a.add_argument("last", type=int)
a.add_argument("--questions", required=True,
               help="--out-questions of heard/24_final_clustering.py")
a.add_argument("--map", required=True, help="sample map written by draw")
a = sub.add_parser("eval")
a.add_argument("--classes", required=True, help="classifications (CSV)")
a.add_argument("--relevance", required=True, help="--out of 17_ckm_relevance.py")
a.add_argument("--unclustered", required=True, type=int, help="number of unclustered needs")
a.add_argument("--out", required=True, help="output CSV")
args = parser.parse_args()

SEED, N = 20261015, 400
CLASSES = ("none", "possible", "core")                   # ordered: a lower index is less CKM
MASKS = [(re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
         (re.compile(r"https?://\S+|www\.\S+"), "[link]"),
         (re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}"), "[phone]"),
         (re.compile(r"\d{6,}"), "[number]")]


def clean(s):
    for rx, rep in MASKS:
        s = rx.sub(rep, s)
    return s.strip()


def wilson(k, n, z=1.96):
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return 100 * p, 100 * (c - h), 100 * (c + h)


def draw():
    t = pq.read_table(args.questions,
                      columns=["cluster", "canonical_question", "final_episode_id"])
    cl = t.column("cluster").to_numpy(zero_copy_only=False)
    cq = t.column("canonical_question").cast("string")
    empty = np.asarray(pc.or_kleene(pc.is_null(cq), pc.equal(pc.utf8_trim_whitespace(cq), ""))
                       .to_numpy(zero_copy_only=False), dtype=bool)
    pop = np.flatnonzero((cl == -1) & ~empty)
    print(f"  records {t.num_rows:,}; without text {int(empty.sum()):,}; clustered "
          f"{int(((cl >= 0) & ~empty).sum()):,}; unclustered {len(pop):,}")
    rng = np.random.default_rng(SEED)
    rows = pop[rng.choice(len(pop), size=N, replace=False)]
    m = pd.DataFrame({"sample_no": np.arange(1, N + 1), "row": rows,
                      "final_episode_id": t.column("final_episode_id").take(rows).to_pylist()})
    if os.path.exists(args.map):
        if not pd.read_csv(args.map).astype(str).equals(m.astype(str)):
            sys.exit(f"{args.map} holds a different draw and is not overwritten")
        print(f"  {args.map} holds this draw and is kept")
    else:
        m.to_csv(args.map, index=False)
        os.chmod(args.map, 0o600)
        print(f"  wrote {args.map}: {N} needs, seed {SEED}")


def show():
    m = pd.read_csv(args.map)
    part = m[(m.sample_no >= args.first) & (m.sample_no <= args.last)].sort_values("sample_no")
    names = pq.ParquetFile(args.questions).schema_arrow.names
    spec = "mentioned_specifics" in names
    cols = ["final_episode_id", "canonical_question"] + (["mentioned_specifics"] if spec else [])
    d = pq.read_table(args.questions, columns=cols).take(part.row.to_numpy()).to_pandas()
    if (d.final_episode_id.astype(str).values != part.final_episode_id.astype(str).values).any():
        sys.exit("sampled rows no longer carry their episode: the file changed since the draw")
    for r, x in zip(part.itertuples(), d.itertuples()):
        print(f"=== {r.sample_no} ===")
        print(f"NEED: {clean(str(x.canonical_question))}")
        if spec:
            sp = x.mentioned_specifics
            try:
                sp = json.loads(sp) if isinstance(sp, str) else sp
            except ValueError:
                pass
            if isinstance(sp, (list, tuple, np.ndarray)):
                sp = "; ".join(str(v) for v in sp)
            sp = "" if sp is None or (isinstance(sp, float) and math.isnan(sp)) else str(sp)
            print(f"SPECIFICS: {clean(sp) if sp else '-'}")
        print()


def evaluate():
    c = pd.read_csv(args.classes, dtype=str, keep_default_na=False)
    if not {"sample_no", "class", "borderline_to"} <= set(c.columns):
        sys.exit("the classifications need the columns sample_no, class, borderline_to")
    c["sample_no"] = c.sample_no.astype(int)
    bt = c.borderline_to
    if (sorted(c.sample_no) != list(range(1, N + 1)) or not c["class"].isin(CLASSES).all()
            or not bt.isin(("",) + CLASSES).all() or (bt == c["class"]).any()):
        sys.exit(f"the classifications must hold sample numbers 1 to {N} once each, a class of "
                 f"{CLASSES} and an empty or different borderline_to")
    T = pd.read_csv(args.relevance)
    ncl, nno = int(T.needs.sum()), args.unclustered
    tot = ncl + nno
    ref = {"core": float(T[T.ckm_class == "core"].share.sum()),
           "core + possible": float(T[T.ckm_class.isin(["core", "possible"])].share.sum())}
    rank = {k: i for i, k in enumerate(CLASSES)}
    cls = c["class"].map(rank).to_numpy()
    alt = bt.map(lambda v: rank.get(v, -1)).to_numpy()
    strict = np.where(alt >= 0, np.minimum(cls, alt), cls)
    lenient = np.where(alt >= 0, np.maximum(cls, alt), cls)
    print(f"  as classified: core {int((cls == 2).sum())}, possible {int((cls == 1).sum())}, "
          f"none {int((cls == 0).sum())}; borderline {int((alt >= 0).sum())}")
    print(f"  clustered needs {ncl:,}: core {ref['core']:.2f} %, core + possible "
          f"{ref['core + possible']:.2f} %; unclustered needs {nno:,}; all needs {tot:,}")
    print(f"\n  {'reading':<16}{'quantity':<18}{'n':>5}{'share':>9}{'95 % (Wilson)':>18}"
          f"{'of all needs':>26}")
    out = []
    for lab, v in (("strict", strict), ("as classified", cls), ("lenient", lenient)):
        for q, thr in (("core", 2), ("core + possible", 1)):
            k = int((v >= thr).sum())
            p, lo, hi = wilson(k, N)
            comb = [(ncl * ref[q] + nno * x) / tot for x in (p, lo, hi)]
            print(f"  {lab:<16}{q:<18}{k:>5}{p:>8.1f}%{f'{lo:.1f}-{hi:.1f}':>18}"
                  f"{f'{comb[0]:.1f} % ({comb[1]:.1f}-{comb[2]:.1f})':>26}")
            out.append(dict(reading=lab, quantity=q, k=k, n=N, share=p, lo=lo, hi=hi,
                            clustered_share=ref[q], all_needs=comb[0], all_lo=comb[1],
                            all_hi=comb[2]))
    pd.DataFrame(out).to_csv(args.out, index=False)
    print(f"\n  wrote {args.out}")


{"draw": draw, "show": show, "eval": evaluate}[args.mode]()
