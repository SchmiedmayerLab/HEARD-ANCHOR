#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Evaluation of the extraction audit: two physicians, 163 episodes, 301 needs.

Each rater returns one JSON file from the audit sheet: per episode the completeness judgement
(did the extraction miss a need, and how many), per need four checks (need rendered faithfully,
reply supported by the transcript, reply carries the substance, status label correct), each
answered yes, borderline or no. The files hold judgements only, no patient text. The script runs
on one rater file or on two.

  A  per rater, on the sample as drawn: each check as yes / borderline / no, the strict (yes) and
     lenient (yes or borderline) rates with Wilson 95 % intervals and a cluster bootstrap over
     episodes, because needs within an episode are not independent; label accuracy per label; the
     direction of every label error; episode completeness and the share of needs recovered
     (needs shown / (shown + missed), an entry of "3 or more" counted as 3).
  B  with --draw and --cells: the same rates by stage and by length band, and reweighted to the
     corpus. The weights are the shares of the fifteen cells of stage and length band in the
     random candidate pool of 21_audit_draw.py; a rate is a ratio estimator (weighted errors over
     weighted needs) with a stratified cluster bootstrap; the label distribution as labelled and
     as corrected, both reweighted.
  C  with two rater files: agreement per check as percent agreement, Cohen's kappa on three
     levels and on no against not no, and the prevalence- and bias-adjusted kappa; the needs
     with a no from either rater, from both and from neither; the disagreements by episode and
     position.
  D  with --draw: the files belong to the draw (seed, counts, and every label of a file equals
     the draw's label at the same episode and position); the script stops otherwise.

Inputs:
  raters     one or two rater files (JSON)
  --draw     the --out of 21_audit_draw.py
  --cells    the --out-cells of 21_audit_draw.py
"""
import argparse
import collections
import json
import math
import sys

import numpy as np

SEED, N_EP, N_Q = 20261011, 163, 301
CHECKS = [("q_faithful", "need rendered faithfully", False),
          ("answer_faithful", "reply supported by the transcript", True),
          ("answer_complete", "reply carries the substance", True),
          ("status", "label correct", False)]
LEVELS = ("yes", "borderline", "no")
LABELS = ("answered", "deferred", "not_answered")
BOOT, BOOT_SEED = 2000, 20261009

ap = argparse.ArgumentParser(description="Evaluation of the extraction audit.")
ap.add_argument("raters", nargs="+", help="one or two rater files (JSON)")
ap.add_argument("--draw", help="--out of 21_audit_draw.py")
ap.add_argument("--cells", help="--out-cells of 21_audit_draw.py")
a = ap.parse_args()
if len(a.raters) > 2:
    sys.exit("ABORT: one or two rater files.")


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return 100 * p, 100 * (c - h), 100 * (c + h)


def load(path):
    d = json.load(open(path))
    if (d.get("seed"), d.get("n_episodes"), d.get("n_questions")) != (SEED, N_EP, N_Q):
        sys.exit(f"STOP: {path} is not this draw: seed {d.get('seed')}, {d.get('n_episodes')} episodes, "
                 f"{d.get('n_questions')} needs (expected {SEED}, {N_EP}, {N_Q}).")
    if len(d["episodes"]) != N_EP or len(d["verdicts"]) != N_Q:
        sys.exit(f"STOP: {path} holds {len(d['episodes'])} episodes and {len(d['verdicts'])} verdicts.")
    return d


R = [load(p) for p in a.raters]
print("=" * 92)
print(f"audit evaluation, {len(R)} rater file(s): " + ", ".join(
    f"{d['rater']} (saved {d['saved']}, complete {d['complete']})" for d in R))
print("=" * 92)

draw = None
if a.draw:
    import pandas as pd
    draw = pd.read_parquet(a.draw).sort_values(["episode", "position"]).reset_index(drop=True)
    if int(draw.seed.iloc[0]) != SEED or len(draw) != N_Q or draw.episode.nunique() != N_EP:
        sys.exit(f"STOP: the draw is seed {int(draw.seed.iloc[0])}, {len(draw)} needs, "
                 f"{draw.episode.nunique()} episodes.")
    key = {(int(r.episode), int(r.position)): r for r in draw.itertuples()}
    for d in R:
        bad = [(v["episode"], v["position"]) for v in d["verdicts"]
               if key[(v["episode"], v["position"])].answer_status != v["status_as_labelled"]]
        if bad:
            sys.exit(f"STOP: {d['rater']}'s labels differ from the draw at {bad[:10]} - not the same sheet.")
    print(f"  D: both seed and every label match the draw ({N_Q} of {N_Q}).")


def rated(v, f, needs_answer):
    if needs_answer and not v["has_extracted_answer"]:
        return False
    return v[f] in LEVELS


def ep_complete(d):
    return {e["episode"]: e for e in d["episodes"]}


rng = np.random.default_rng(BOOT_SEED)


def cluster_boot(units, stat):
    """units: list of per-episode tuples; stat: function on a list of units -> value"""
    n = len(units)
    vals = [stat([units[i] for i in rng.integers(0, n, n)]) for _ in range(BOOT)]
    return np.nanpercentile(vals, 2.5), np.nanpercentile(vals, 97.5)


for d in R:
    V, E = d["verdicts"], ep_complete(d)
    print(f"\n{'-' * 92}\n  A  rater {d['rater']} - the sample as drawn\n{'-' * 92}")
    gaps = [(v["episode"], v["position"], f) for v in V for f, _, na in CHECKS
            if (not na or v["has_extracted_answer"]) and v[f] not in LEVELS]
    gaps += [(e, "-", "completeness") for e, x in E.items() if x["complete"] not in ("yes", "no")]
    nolab = [(v["episode"], v["position"]) for v in V if v["status"] == "no" and not v["status_should_be"]]
    print(f"  incomplete fields: {len(gaps)}  {gaps}")
    if nolab:
        print(f"  label 'no' without a corrected label: {nolab}")
    byep = collections.defaultdict(list)
    for v in V:
        byep[v["episode"]].append(v)
    print(f"\n  {'check':<36}{'rated':>6}{'yes':>5}{'bord':>5}{'no':>4}   {'strict %':>9} {'(Wilson 95 %)':<15}"
          f"{'cluster boot':<15}{'lenient %':>10}{'no %':>7}")
    for f, lab, na in CHECKS:
        X = [v for v in V if rated(v, f, na)]
        c = collections.Counter(v[f] for v in X)
        s, lo, hi = wilson(c["yes"], len(X))
        units = [[v[f] for v in vs if rated(v, f, na)] for vs in byep.values()]
        units = [u for u in units if u]
        blo, bhi = cluster_boot(units, lambda us: 100 * sum(x == "yes" for u in us for x in u) / max(1, sum(len(u) for u in us)))
        print(f"  {lab:<36}{len(X):>6}{c['yes']:>5}{c['borderline']:>5}{c['no']:>4}   {s:>9.1f} ({lo:4.1f}-{hi:5.1f})  "
              f"({blo:4.1f}-{bhi:5.1f})  {100 * (c['yes'] + c['borderline']) / len(X):>9.1f}{100 * c['no'] / len(X):>7.1f}")
    print("\n  label accuracy per label (status = yes):")
    for lab in LABELS:
        X = [v for v in V if v["status_as_labelled"] == lab and v["status"] in LEVELS]
        c = collections.Counter(v["status"] for v in X)
        s, lo, hi = wilson(c["yes"], len(X))
        print(f"    {lab:<14}{c['yes']:>4} / {len(X):<4}= {s:5.1f} %  (Wilson {lo:4.1f}-{hi:5.1f});  borderline {c['borderline']}, no {c['no']}")
    print("\n  label errors, label -> correct label:")
    M = collections.Counter((v["status_as_labelled"], v["status_should_be"] or "(none given)") for v in V if v["status"] == "no")
    rank = {"answered": 2, "deferred": 1, "not_answered": 0}
    for (x, y), n in sorted(M.items()):
        how = "" if y not in rank else ("  label LOWER than correct (downgrade)" if rank[x] < rank[y] else "  label HIGHER than correct (upgrade)")
        print(f"    {x:<14}-> {y:<14}{n:>3}{how}")
    down = sum(n for (x, y), n in M.items() if y in rank and rank[x] < rank[y])
    up = sum(n for (x, y), n in M.items() if y in rank and rank[x] > rank[y])
    print(f"    downgrades {down}, upgrades {up}")
    true = collections.Counter()
    for v in V:
        if v["status"] in ("yes", "borderline"):
            true[v["status_as_labelled"]] += 1
        elif v["status"] == "no" and v["status_should_be"] in rank:
            true[v["status_should_be"]] += 1
    nt = sum(true.values())
    labd = collections.Counter(v["status_as_labelled"] for v in V if v["status"] in LEVELS and (v["status"] != "no" or v["status_should_be"] in rank))
    print("    distribution, as labelled -> as corrected (sample, needs with a valid label): " + ", ".join(
        f"{lab} {100 * labd[lab] / nt:.1f} -> {100 * true[lab] / nt:.1f} %" for lab in LABELS) + f"  (n {nt})")
    X = [x for x in E.values() if x["complete"] in ("yes", "no")]
    k = sum(x["complete"] == "yes" for x in X)
    s, lo, hi = wilson(k, len(X))
    missed = sum(int(x["n_missed"][0]) for x in X if x["complete"] == "no" and x["n_missed"][:1].isdigit())
    three = sum(1 for x in X if x["complete"] == "no" and x["n_missed"].startswith("3"))
    shown = sum(x["n_questions_shown"] for x in X)
    rs, rlo, rhi = wilson(shown, shown + missed)
    print(f"\n  completeness: {k} of {len(X)} episodes complete = {s:.1f} % (Wilson {lo:.1f}-{hi:.1f}); "
          f"{missed} needs missed in {len(X) - k} episodes" + (f" ({three} of them '3 or more', counted as 3: a lower bound)" if three else ""))
    print(f"  need-level recall: {shown} / ({shown} + {missed}) = {rs:.1f} % (Wilson {rlo:.1f}-{rhi:.1f})")
    by = collections.defaultdict(lambda: [0, 0])
    for x in X:
        b = min(x["n_questions_shown"], 4)
        by[b][0] += 1
        by[b][1] += x["complete"] == "no"
    print("  incomplete episodes by number of needs shown: " + ", ".join(
        f"{'4+' if b == 4 else b}: {by[b][1]} of {by[b][0]}" for b in sorted(by)))
    print(f"  episodes with a rater note: {sum(bool(x['note'].strip()) for x in E.values())}")

    if draw is not None and a.cells:
        import pandas as pd
        print(f"\n{'-' * 92}\n  B  rater {d['rater']} - by stratum, and reweighted to the corpus\n{'-' * 92}")
        cells = pd.read_csv(a.cells)
        cells["w"] = cells.available / cells.available.sum()
        epmeta = draw.groupby("episode").agg(stage=("ckm_stage", "first"), band=("length_band", "first")).reset_index()
        W = {(r.length_band, r.ckm_stage): r.w for r in cells.itertuples()}
        nsamp = epmeta.groupby(["band", "stage"]).size().to_dict()
        epw = {r.episode: W[(r.band, r.stage)] / nsamp[(r.band, r.stage)] for r in epmeta.itertuples()}
        meta = {r.episode: (r.stage, r.band) for r in epmeta.itertuples()}
        print(f"  cell weights from the candidate pool ({int(cells.available.sum()):,} episodes); sample per cell "
              f"{min(nsamp.values())}-{max(nsamp.values())} episodes")

        def need_rate(vs_by_ep, f, na, ok=("yes",), weights=None):
            num = den = 0.0
            for e, vs in vs_by_ep.items():
                w = 1.0 if weights is None else weights[e]
                X = [v for v in vs if rated(v, f, na)]
                num += w * sum(v[f] in ok for v in X)
                den += w * len(X)
            return 100 * num / den if den else float("nan")

        def ep_rate(eps, weights=None):
            num = den = 0.0
            for e in eps:
                x = E[e]
                if x["complete"] not in ("yes", "no"):
                    continue
                w = 1.0 if weights is None else weights[e]
                num += w * (x["complete"] == "yes")
                den += w
            return 100 * num / den if den else float("nan")

        for axis, idx in (("stage", 0), ("band", 1)):
            print(f"\n  by {axis}:  {'level':<9}{'eps':>5}{'needs':>7}" + "".join(f"{lab[:14]:>16}" for _, lab, _ in CHECKS) + f"{'complete ep':>13}")
            for lev in sorted({m[idx] for m in meta.values()}):
                eps = [e for e in byep if meta[e][idx] == lev]
                sub = {e: byep[e] for e in eps}
                print(f"  {'':<10}{lev:<9}{len(eps):>5}{sum(len(byep[e]) for e in eps):>7}" + "".join(
                    f"{need_rate(sub, f, na):>15.1f}%" for f, _, na in CHECKS) + f"{ep_rate(eps):>12.1f}%")

        strata = collections.defaultdict(list)
        for e in byep:
            strata[(meta[e][1], meta[e][0])].append(e)

        def boot_w(fun):
            vals = []
            for _ in range(BOOT):
                pick = []
                for cell, eps in strata.items():
                    pick += [eps[i] for i in rng.integers(0, len(eps), len(eps))]
                cnt = collections.Counter(pick)
                ww = {}
                for e, m in cnt.items():
                    ww[e] = epw[e] * m
                vals.append(fun({e: byep[e] for e in cnt}, ww, list(cnt)))
            return np.nanpercentile(vals, 2.5), np.nanpercentile(vals, 97.5)

        print(f"\n  reweighted to the corpus (stratified cluster bootstrap, {BOOT} draws):")
        print(f"    {'check':<36}{'sample':>8}{'corpus':>8}  95 % interval")
        for f, lab, na in CHECKS:
            s0 = need_rate(byep, f, na)
            s1 = need_rate(byep, f, na, weights=epw)
            lo, hi = boot_w(lambda vb, ww, eps, f=f, na=na: need_rate(vb, f, na, weights=ww))
            print(f"    {lab:<36}{s0:>7.1f}%{s1:>7.1f}%  {lo:.1f}-{hi:.1f}")
        s0, s1 = ep_rate(list(byep)), ep_rate(list(byep), epw)
        lo, hi = boot_w(lambda vb, ww, eps: ep_rate(eps, ww))
        print(f"    {'episode complete':<36}{s0:>7.1f}%{s1:>7.1f}%  {lo:.1f}-{hi:.1f}")
        lab_w, true_w = collections.Counter(), collections.Counter()
        for e, vs in byep.items():
            for v in vs:
                if v["status"] in ("yes", "borderline"):
                    lab_w[v["status_as_labelled"]] += epw[e]
                    true_w[v["status_as_labelled"]] += epw[e]
                elif v["status"] == "no" and v["status_should_be"] in rank:
                    lab_w[v["status_as_labelled"]] += epw[e]
                    true_w[v["status_should_be"]] += epw[e]
        t = sum(true_w.values())
        print("    label distribution reweighted, as labelled -> as corrected: " + ", ".join(
            f"{lab} {100 * lab_w[lab] / t:.1f} -> {100 * true_w[lab] / t:.1f} %" for lab in LABELS))

if len(R) == 2:
    print(f"\n{'-' * 92}\n  C  agreement between {R[0]['rater']} and {R[1]['rater']}\n{'-' * 92}")

    def kappa(pairs, cats):
        n = len(pairs)
        if n == 0:
            return float("nan"), float("nan"), float("nan")
        po = sum(x == y for x, y in pairs) / n
        pe = sum((sum(x == c for x, _ in pairs) / n) * (sum(y == c for _, y in pairs) / n) for c in cats)
        k = (po - pe) / (1 - pe) if pe < 1 else float("nan")
        pabak = (len(cats) * po - 1) / (len(cats) - 1)
        return 100 * po, k, pabak

    A = {(v["episode"], v["position"]): v for v in R[0]["verdicts"]}
    B = {(v["episode"], v["position"]): v for v in R[1]["verdicts"]}
    print(f"  {'check':<36}{'n':>5}{'agree %':>9}{'kappa 3':>9}{'PABAK 3':>9}{'kappa no':>10}{'PABAK no':>10}")
    dis = {}
    for f, lab, na in CHECKS:
        P = [(A[k][f], B[k][f]) for k in A if rated(A[k], f, na) and rated(B[k], f, na)]
        po, k3, pb3 = kappa(P, LEVELS)
        Pb = [(x == "no", y == "no") for x, y in P]
        _, k2, pb2 = kappa(Pb, (True, False))
        print(f"  {lab:<36}{len(P):>5}{po:>9.1f}{k3:>9.2f}{pb3:>9.2f}{k2:>10.2f}{pb2:>10.2f}")
        dis[f] = [k for k in A if rated(A[k], f, na) and rated(B[k], f, na) and A[k][f] != B[k][f]]
    EA, EB = ep_complete(R[0]), ep_complete(R[1])
    P = [(EA[e]["complete"], EB[e]["complete"]) for e in EA if EA[e]["complete"] in ("yes", "no") and EB[e]["complete"] in ("yes", "no")]
    po, k2, pb = kappa(P, ("yes", "no"))
    print(f"  {'episode complete':<36}{len(P):>5}{po:>9.1f}{'':>9}{'':>9}{k2:>10.2f}{pb:>10.2f}")
    print("\n  needs with a no from the first rater, the second, both, either and neither:")
    print(f"  {'check':<36}{'n':>5}{'first':>7}{'second':>8}{'both':>6}{'either':>8}{'neither %':>11}")
    for f, lab, na in CHECKS:
        X = [(A[k][f] == "no", B[k][f] == "no") for k in A if rated(A[k], f, na) and rated(B[k], f, na)]
        both, either = sum(p and q for p, q in X), sum(p or q for p, q in X)
        print(f"  {lab:<36}{len(X):>5}{sum(p for p, _ in X):>7}{sum(q for _, q in X):>8}{both:>6}"
              f"{either:>8}{100 * (len(X) - either) / len(X):>11.1f}")
    print("\n  disagreements (episode, position):")
    for f, lab, _ in CHECKS:
        print(f"    {lab:<36}{len(dis[f]):>4}  {dis[f]}")
    print(f"    {'episode complete':<36}{sum(x != y for x, y in P):>4}  "
          f"{[e for e in EA if EA[e]['complete'] in ('yes', 'no') and EB[e]['complete'] in ('yes', 'no') and EA[e]['complete'] != EB[e]['complete']]}")
print("\n  done")
