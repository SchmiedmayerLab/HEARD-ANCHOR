#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The cohort flow: the patients remaining at each step of the cohort construction in a chain of
boxes, with the patients excluded at each step in a box to the right and, where a step has
several reasons, the reasons indented under its header line.

The counts are those of analysis/27_cohort_flow.py, as the study reports them; the script
checks that every step and every split adds up before it draws. Main boxes are wide enough that
no wrapped line holds a single word; a reason that still wraps continues one indent further, so
that its second line cannot be read as another reason. 180 mm wide; type is 7 pt in Arial,
Helvetica, Liberation Sans or Arimo, whichever is installed first.

Output:
  --out  PNG at 600 dpi; a PDF with the same name beside it, the fonts embedded
"""
import argparse
import glob
import os
import sys
from itertools import combinations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, Rectangle

parser = argparse.ArgumentParser(
    description="The cohort flow: the patients remaining and excluded at each step.")
parser.add_argument("--out", required=True, help="output PNG; the PDF is written beside it")
args = parser.parse_args()

OUT = args.out
C_TEXT, C_MUTED = "#1A1A1A", "#5A6470"
MM = 1 / 25.4
W_MM = 180.0
FS, LW = 7.0, 1.0
PAD, LINE_MM = 2.0, FS * 1.25 / 72 * 25.4

# ---- the numbers, and the checks that tie them together ----------------------------------------------------
CHAIN = [4_139_325, 1_613_341, 792_962, 791_023, 780_114, 603_327, 569_252]
EXCL = [2_525_984, 820_379, 1_939, 10_909, 176_787, 34_075]
SPLIT = {0: [2_484_360, 41_597, 27], 1: [250_898, 167_506, 400_672, 1_303]}
FAIL = []
for i, e in enumerate(EXCL):
    if CHAIN[i] - CHAIN[i + 1] != e:
        FAIL.append(f"step {i + 1}: {CHAIN[i]:,} - {CHAIN[i + 1]:,} != {e:,}")
for i, parts in SPLIT.items():
    if sum(parts) != EXCL[i]:
        FAIL.append(f"split of {EXCL[i]:,}: {sum(parts):,}")
if 4_139_325 - 2_484_360 != 1_654_965 or 1_654_965 - 41_597 - 27 != 1_613_341:   # the merged first step
    FAIL.append("the merged first step")
if CHAIN[0] - sum(EXCL) != CHAIN[-1]:
    FAIL.append("sum of all exclusions")
print(f"  checks: every step and split adds up: {'yes' if not FAIL else FAIL}")
if FAIL:
    sys.exit(f"STOP: {FAIL}")


def n(x):
    return f"{x:,}"


MAIN = [
    f"{n(CHAIN[0])} patients in the data extract",
    f"{n(CHAIN[1])} adults alive at export, with research consent, with at least one portal message",
    f"{n(CHAIN[2])} with codable clinical data and a medical advice request message (analytic frame)",
    f"{n(CHAIN[3])} stageable in at least one calendar year",
    f"{n(CHAIN[4])} with a messaging episode in a staged year (messaging corpus)",
    f"{n(CHAIN[5])} with at least one extracted need",
    f"{n(CHAIN[6])} with at least one clustered need",
]
SIDE = [
    [f"{n(EXCL[0])} excluded", f"{n(SPLIT[0][0])} without a portal message",
     f"{n(SPLIT[0][1])} recorded as deceased at export",
     f"{n(SPLIT[0][2])} under 18 in 2026, or without a valid patient record or birth date"],
    [f"{n(EXCL[1])} excluded", f"{n(SPLIT[1][0])} without codable clinical data",
     f"{n(SPLIT[1][1])} without a message in the medical advice request channel",
     f"{n(SPLIT[1][2])} without either", f"{n(SPLIT[1][3])} with both, but in different exports"],
    [f"{n(EXCL[2])} not stageable in any calendar year"],
    [f"{n(EXCL[3])} wrote only in years without an assignable stage"],
    [f"{n(EXCL[4])} without an extracted need: no message of their own in an episode of a staged year, "
     f"or messages that yielded no need"],
    [f"{n(EXCL[5])} whose needs all fall outside any cluster"],
]

FONT_PREFIX = {"Arial": ("Arial", "arial"), "Helvetica": ("Helvetica",), "Liberation Sans": ("LiberationSans-",),
               "Arimo": ("Arimo",)}
FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
             os.path.expanduser("~/.local/share/fonts")]


def pick_font():
    """Arial, Helvetica, Liberation Sans, Arimo - the first one installed; if matplotlib's font cache
    misses a family, its files are looked up in the system font folders and registered."""
    for fam in ("Arial", "Helvetica", "Liberation Sans", "Arimo"):
        try:
            return fam, font_manager.findfont(font_manager.FontProperties(family=fam), fallback_to_default=False)
        except ValueError:
            pass
        files = sorted({p for d in FONT_DIRS for p in glob.glob(os.path.join(d, "**", "*"), recursive=True)
                        if os.path.basename(p).startswith(FONT_PREFIX[fam]) and p.lower().endswith((".ttf", ".otf", ".ttc"))})
        for p in files:
            font_manager.fontManager.addfont(p)
        if files:
            print(f"  {fam}: not in matplotlib's font cache; registered {len(files)} file(s) from the system font folders")
            try:
                return fam, font_manager.findfont(font_manager.FontProperties(family=fam), fallback_to_default=False)
            except ValueError:
                continue
    sys.exit("ABORT: none of Arial, Helvetica, Liberation Sans, Arimo is installed - no silent fallback.")


FONT, FONT_PATH = pick_font()
print(f"  font: {FONT} ({FONT_PATH})")
plt.rcParams.update({"font.family": FONT, "font.size": FS, "pdf.fonttype": 42, "ps.fonttype": 42,
                     "text.color": C_TEXT, "figure.facecolor": "white", "savefig.facecolor": "white"})

MAIN_X0, MAIN_X1 = 2.0, 92.0          # wide enough that every main line breaks without a lone word
SIDE_X0, SIDE_X1 = 97.0, 178.0          # 81 mm: the indented reasons stay on one line
fig = plt.figure(figsize=(W_MM * MM, 150 * MM))
_r = fig.canvas.get_renderer()


def text_w_mm(s):
    t = fig.text(0, 0, s, fontsize=FS)
    w = t.get_window_extent(_r).width / fig.dpi / MM
    t.remove()
    return w


# a wrapped line should not end on an article, a conjunction or a short preposition
WEAK_END = {"a", "an", "the", "and", "or", "of", "to", "in", "by", "as", "at", "for", "with"}


def wrap(s, width_mm):
    """The fewest lines that fit; among the ways to break into that many, the one with no line holding a
    single word where avoidable, then the fewest lines ending on a weak word, then the most even."""
    words = s.split()
    if text_w_mm(s) <= width_mm or len(words) == 1:
        return [s]
    for k in range(2, len(words) + 1):
        best = None
        for cut in combinations(range(1, len(words)), k - 1):
            parts = [" ".join(words[a:b]) for a, b in zip((0,) + cut, cut + (len(words),))]
            ws = [text_w_mm(x) for x in parts]
            if max(ws) > width_mm:
                continue
            weak = sum(x.split()[-1].lower() in WEAK_END for x in parts[:-1])
            key = (sum(len(x.split()) == 1 for x in parts), weak, max(ws))
            if best is None or key < best[0]:
                best = (key, parts)
        if best is not None:
            return best[1]
    return words


INDENT = 3.0                          # the reasons under a split box's header line


def rows_of(lines, width, indent_parts=False):
    """(line, indent in mm) for every wrapped line; with indent_parts every line after the header is
    indented, and a reason that still wraps continues one indent further (hanging), so that its second
    line cannot be read as another reason."""
    out = []
    for j, s in enumerate(lines):
        if indent_parts and j > 0:
            parts = wrap(s, width - 2 * PAD - 2 * INDENT) if text_w_mm(s) > width - 2 * PAD - INDENT else [s]
            out += [(r, INDENT if k == 0 else 2 * INDENT) for k, r in enumerate(parts)]
        else:
            out += [(r, 0.0) for r in wrap(s, width - 2 * PAD)]
    return out


main_rows = [rows_of([s], MAIN_X1 - MAIN_X0) for s in MAIN]
side_rows = [rows_of(s, SIDE_X1 - SIDE_X0, indent_parts=len(s) > 1) for s in SIDE]
if [sum(ind > 0 for _, ind in rows) > 0 for rows in side_rows] != [len(s) > 1 for s in SIDE]:
    sys.exit("ABORT: the indented reasons are not exactly those of the split boxes.")
lone = [s for rows in main_rows + side_rows for s, _ in rows if len(rows) > 1 and len(s.split()) == 1]
if lone:
    sys.exit(f"ABORT: a wrapped line holds a single word: {lone}")
h = lambda rows: len(rows) * LINE_MM + 2 * PAD
y = 2.0
pos_main, pos_side = [], []
for i, rows in enumerate(main_rows):
    pos_main.append((y, y + h(rows)))
    y += h(rows)
    if i < len(side_rows):
        hs = h(side_rows[i])
        gap = max(hs + 4.0, 9.0)
        ys0 = y + (gap - hs) / 2
        pos_side.append((ys0, ys0 + hs))
        y += gap
H_MM = y + 2.0
fig.set_size_inches(W_MM * MM, H_MM * MM)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W_MM)
ax.set_ylim(H_MM, 0)
ax.axis("off")


def box(x0, x1, y0, y1, rows):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, edgecolor=C_MUTED, lw=LW))
    for k, (s, ind) in enumerate(rows):
        ax.text(x0 + PAD + ind, y0 + PAD + (k + 0.5) * LINE_MM, s, fontsize=FS, color=C_TEXT, va="center")


def arrow(p, q):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>,head_length=4,head_width=2.2", color=C_MUTED,
                                 lw=LW, shrinkA=0, shrinkB=0, mutation_scale=1))


xm = (MAIN_X0 + MAIN_X1) / 2
for i, rows in enumerate(main_rows):
    y0, y1 = pos_main[i]
    box(MAIN_X0, MAIN_X1, y0, y1, rows)
    if i + 1 < len(main_rows):
        arrow((xm, y1), (xm, pos_main[i + 1][0]))
for i, rows in enumerate(side_rows):
    y0, y1 = pos_side[i]
    box(SIDE_X0, SIDE_X1, y0, y1, rows)
    arrow((xm, (y0 + y1) / 2), (SIDE_X0, (y0 + y1) / 2))

fig.canvas.draw()
_r = fig.canvas.get_renderer()
if any(not fig.bbox.contains(*t.get_window_extent(_r).p1) for t in fig.findobj(matplotlib.text.Text) if t.get_text().strip()):
    sys.exit("ABORT: text outside the figure.")

os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
PDF = os.path.splitext(OUT)[0] + ".pdf"
fig.savefig(OUT, dpi=600)
fig.savefig(PDF, metadata={"CreationDate": None})   # no date: same input, same bytes
print(f"\n  wrote {OUT} and {PDF} ({W_MM:.0f} x {H_MM:.1f} mm)")
