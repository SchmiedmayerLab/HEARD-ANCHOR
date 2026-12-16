#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Every patient's first stage to last (a), and the stage composition of the messaging cohort year
by year (b).

Panel a draws the patients of the panel as ribbons from the first stage seen to the last: a
block per stage on each side, its height the number of patients, with the count and the share
beside it; a ribbon is red where the last stage is higher than the first, blue where it is lower
and grey where the two are the same. Panel b stacks, per calendar year, the shares of the five
stages among the patients who sent a message that year; years with fewer than 5,000 such
patients are left out.

The figure is 180 mm wide with the two panels filling the width and the keys in one row below
them; type is 7 pt, the counts beside the blocks and the tick labels 6 pt, in Liberation Sans or
Arimo. The run stops if a text overlaps another or a block, or lies outside the figure.

Inputs:
  --trajectories  the table written by analysis/02_stage_trajectories.py (its --out): one row
                  per patient with first_sr, last_sr and years
  --mix           step 2 of analysis/18_stage_mix.sql saved as CSV: per year yr,
                  messaging_patients and pct_stage0 to pct_stage4
Output:
  --out           PNG at 600 dpi; a PDF with the same name beside it, the fonts embedded
"""
import argparse
import glob
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path

parser = argparse.ArgumentParser(
    description="First stage to last per patient, and the stage mix per year.")
parser.add_argument("--trajectories", required=True,
                    help="table written by analysis/02_stage_trajectories.py")
parser.add_argument("--mix", required=True, help="step 2 of analysis/18_stage_mix.sql as CSV")
parser.add_argument("--out", required=True, help="output PNG; the PDF is written beside it")
args = parser.parse_args()

TRJ = args.trajectories
MIX = args.mix
OUT = args.out

# ---- colours ---------------------------------------------------------------------------------------------------
C_T, C_M = "#1A1A1A", "#5A6470"
C_UP, C_DN, C_FL = "#9E3D2E", "#2E6E8E", "#C9CED4"
STAGE_C = ["#D8DEE4", "#BCC7D2", "#9AA9BA", "#7A8CA3", "#4F6377"]
MIN_PATIENTS = 5000                   # a year of panel b needs this many messaging patients

# ---- type and size -----------------------------------------------------------------------------------------------------------
MM = 1 / 25.4
W_MM, EDGE, H_MAX = 180.0, 1.0, 170.0
FS, FS_SMALL, DPI = 7.0, 6.0, 600
LW_AX = 1.0
FAIL = []


def check(lab, ok, detail=""):
    if not ok:
        FAIL.append(lab)
    print(f"    {lab:<84}{'ok' if ok else '*** FAILS ***'}  {detail}", flush=True)


def stop():
    if FAIL:
        sys.exit(f"\n  *** STOP: {FAIL} - nothing written. ***")


# ---- the data -------------------------------------------------------------------------------------------------------------------
if not os.path.exists(TRJ):
    sys.exit(f"run analysis/02_stage_trajectories.py first - {TRJ} not found")
pat = pd.read_csv(TRJ, usecols=["first_sr", "last_sr", "years"])
mix = pd.read_csv(MIX)

print("\n  the values")
ct = pd.crosstab(pat.first_sr, pat.last_sr).reindex(index=range(5), columns=range(5), fill_value=0)
tot = int(ct.values.sum())
lsum, rsum = ct.sum(axis=1).values, ct.sum(axis=0).values
same, up, down = int(np.trace(ct.values)), int(np.triu(ct.values, 1).sum()), int(np.tril(ct.values, -1).sum())
print(f"    {len(pat):,} patients, {int(pat.years.sum()):,} staged patient-years; "
      f"same first and last stage / advanced / fell back {same:,} / {up:,} / {down:,}")
need = ["yr", "messaging_patients"] + [f"pct_stage{k}" for k in range(5)]
check("the stage-mix file has its columns", all(c in mix.columns for c in need))
stop()
thin = mix[mix.messaging_patients < MIN_PATIENTS]
mix = mix[mix.messaging_patients >= MIN_PATIENTS].reset_index(drop=True)
print(f"    panel b: years {int(mix.yr.min())}-{int(mix.yr.max())}; left out with fewer than "
      f"{MIN_PATIENTS:,} messaging patients: {sorted(thin.yr.astype(int)) or 'none'}")
sums = mix[[f"pct_stage{k}" for k in range(5)]].sum(axis=1)
check("each year's stage shares sum to 100 (within 0.5)", (sums - 100).abs().max() <= 0.5, f"worst {(sums - 100).abs().max():.2f}")
stop()

# ---- font --------------------------------------------------------------------------------------------------------------------
FONT_PREFIX = {"Liberation Sans": ("LiberationSans-",), "Arimo": ("Arimo",)}
FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts")]


def pick_font():
    for fam in ("Liberation Sans", "Arimo"):
        try:
            return fam, font_manager.findfont(font_manager.FontProperties(family=fam), fallback_to_default=False)
        except ValueError:
            pass
        files = sorted({p for d in FONT_DIRS for p in glob.glob(os.path.join(d, "**", "*"), recursive=True)
                        if os.path.basename(p).startswith(FONT_PREFIX[fam]) and p.lower().endswith((".ttf", ".otf"))})
        for p in files:
            font_manager.fontManager.addfont(p)
        if files:
            print(f"  {fam}: not in matplotlib's font cache; registered {len(files)} file(s) from the system font folders")
            try:
                return fam, font_manager.findfont(font_manager.FontProperties(family=fam), fallback_to_default=False)
            except ValueError:
                continue
    sys.exit("ABORT: neither Liberation Sans nor Arimo is installed - no silent fallback.")


FONT, FONT_PATH = pick_font()
print(f"\n  font: {FONT} ({FONT_PATH})")
plt.rcParams.update({"font.family": FONT, "font.size": FS, "text.color": C_T, "pdf.fonttype": 42, "ps.fonttype": 42,
                     "axes.linewidth": LW_AX, "xtick.major.width": LW_AX, "ytick.major.width": LW_AX,
                     "xtick.major.size": 2.5, "ytick.major.size": 2.5, "figure.facecolor": "white", "savefig.facecolor": "white"})

# ---- panel a's geometry in data units ---------------------------------------------------------------------------------------
GAP, XL, XR, BW = 0.020, 0.085, 0.915, 0.038
XLIM, YLIM = (-0.075, 1.075), (-0.055, 1.075)
span = 1 - 4 * GAP
lb, rb, y = {}, {}, 0.0
for s in range(5):
    lb[s] = (y, y + lsum[s] / tot * span)
    y += lsum[s] / tot * span + GAP
y = 0.0
for s in range(5):
    rb[s] = (y, y + rsum[s] / tot * span)
    y += rsum[s] / tot * span + GAP
MINH = 0.006
ASPECT_A, B_OF_A = 7.41 / 6.12, 0.260 / 0.545        # the panels' proportions: a 1.21 : 1; b 0.477 of a's width
GAP_AB, GAP_LEG = 5.0, 2.0                           # mm: between a's ink and b's; from b's x label to the key row


def pct_txt(n):
    pc = 100 * n / tot
    return f"{pc:.1f}%" if pc < 10 else f"{pc:.0f}%"      # one decimal below ten percent, none above


def build(A_X0, A_W, BOTTOM, H_FIG):
    """the whole figure, panel a's axes at A_X0 (mm), A_W wide, its bottom BOTTOM mm above the figure's bottom"""
    A_H = A_W / ASPECT_A
    B_W = B_OF_A * A_W
    fig = plt.figure(figsize=(W_MM * MM, H_FIG * MM))
    r = fig.canvas.get_renderer()
    k = fig.dpi * MM
    texts = []
    ax = fig.add_axes([A_X0 / W_MM, BOTTOM / H_FIG, A_W / W_MM, A_H / H_FIG])
    ax.set_xlim(*XLIM)
    ax.set_ylim(*YLIM)
    ax.set_axis_off()
    texts.append(ax.set_title("a", fontsize=FS, fontweight="bold", loc="left", color=C_T, pad=4))
    mm_y = (YLIM[1] - YLIM[0]) / A_H                 # data units per mm, vertically
    hd, hc = FS * 1.2 / 72 * 25.4, 2 * FS_SMALL * 1.2 / 72 * 25.4
    for s in range(5):
        for x0, box, xt, ha, n in ((XL - BW, lb, XL - BW - 0.018, "right", lsum[s]), (XR, rb, XR + BW + 0.018, "left", rsum[s])):
            h = box[s][1] - box[s][0]
            if h < MINH:
                continue
            ax.add_patch(plt.Rectangle((x0, box[s][0]), BW, h, facecolor=STAGE_C[s], edgecolor="none"))
            mid = np.mean(box[s])
            if h > 0.055:                            # the digit above its count and share, the stack centred on the block
                top = mid + (hd + 0.3 + hc) / 2 * mm_y
                if top - (hd + 0.3 + hc) * mm_y < box[s][0]:     # taller than its block: raised to the block's bottom
                    top = box[s][0] + (hd + 0.3 + hc) * mm_y
                texts.append(ax.text(xt, top - hd / 2 * mm_y, f"{s}", ha=ha, va="center", fontsize=FS, color=C_T, fontweight="bold"))
                texts.append(ax.text(xt, top - (hd + 0.3 + hc / 2) * mm_y, f"{n:,}\n{pct_txt(n)}", ha=ha, va="center",
                                     fontsize=FS_SMALL, color=C_M, linespacing=1.2))
            else:                                    # too thin to stack: digit and figures side by side
                sgn = -1 if ha == "right" else 1
                texts.append(ax.text(xt, mid, f"{s}", ha=ha, va="center", fontsize=FS, color=C_T, fontweight="bold"))
                texts.append(ax.text(xt + sgn * 0.030, mid, f"{n:,} · {pct_txt(n)}", ha=ha, va="center", fontsize=FS_SMALL, color=C_M))
    lcur = {s: lb[s][0] for s in range(5)}
    rcur = {s: rb[s][0] for s in range(5)}
    for i, j in sorted(((a, b) for a in range(5) for b in range(5)), key=lambda t: -ct.values[t[0], t[1]]):
        n = ct.values[i, j]
        if n == 0:
            continue
        h = n / tot * span
        y0, y1, z0, z1 = lcur[i], lcur[i] + h, rcur[j], rcur[j] + h
        lcur[i] += h
        rcur[j] += h
        col = C_UP if j > i else (C_DN if j < i else C_FL)
        mx = (XL + XR) / 2
        verts = [(XL, y0), (mx, y0), (mx, z0), (XR, z0), (XR, z1), (mx, z1), (mx, y1), (XL, y1), (XL, y0)]
        codes = [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4, Path.LINETO, Path.CURVE4, Path.CURVE4, Path.CURVE4, Path.CLOSEPOLY]
        ax.add_patch(PathPatch(Path(verts, codes), facecolor=col, edgecolor="none", alpha=0.82 if j != i else 0.42, zorder=2))
    texts.append(ax.text(XL - BW / 2, 1.052, "FIRST STAGE SEEN", ha="center", fontsize=FS, color=C_M, fontweight="bold"))
    texts.append(ax.text(XR + BW / 2, 1.052, "LAST STAGE SEEN", ha="center", fontsize=FS, color=C_M, fontweight="bold"))
    fig.canvas.draw()
    a_right = max(t.get_window_extent(r).x1 for t in texts) / k                     # a's rightmost ink, mm

    # ---- b: placed GAP_AB right of a's ink, measured from its own y label ----
    axB = fig.add_axes([0.5, BOTTOM / H_FIG, B_W / W_MM, A_H / H_FIG])
    yrs = mix.yr.to_numpy()
    sh = np.array([mix[f"pct_stage{q}"].to_numpy() for q in range(5)])
    axB.stackplot(yrs, sh, colors=STAGE_C, edgecolor="none", labels=[f"Stage {q}" for q in range(5)])
    axB.set_xlim(yrs.min(), yrs.max())
    axB.set_ylim(0, 100)
    yl = axB.set_ylabel("percent of that year's patients", fontsize=FS)
    xl = axB.set_xlabel("calendar year", fontsize=FS)
    axB.tick_params(labelsize=FS_SMALL)
    for sp in ("top", "right"):
        axB.spines[sp].set_visible(False)
    texts.append(axB.set_title("b", fontsize=FS, fontweight="bold", loc="left", color=C_T, pad=4))
    fig.canvas.draw()
    off = (axB.get_window_extent(r).x0 - min([yl.get_window_extent(r).x0] +
           [t.get_window_extent(r).x0 for t in ticklabels(axB) if t in axB.get_yticklabels()])) / k
    B_X0 = a_right + GAP_AB + off
    axB.set_position([B_X0 / W_MM, BOTTOM / H_FIG, B_W / W_MM, A_H / H_FIG])

    # ---- the keys, one row under both panels ----
    fig.canvas.draw()
    leg_top = xl.get_window_extent(r).y0 / k - GAP_LEG
    legA = ax.legend(handles=[Patch(facecolor=C_UP, alpha=0.82, label="advanced"),
                              Patch(facecolor=C_FL, alpha=0.55, label="same first and last stage"),
                              Patch(facecolor=C_DN, alpha=0.82, label="fell back")],
                     frameon=False, fontsize=FS, loc="upper left", ncol=3, bbox_to_anchor=(A_X0 / W_MM, leg_top / H_FIG),
                     bbox_transform=fig.transFigure, handlelength=1.4, handleheight=0.9, columnspacing=1.8,
                     borderaxespad=0, borderpad=0)
    legB = axB.legend(fontsize=FS, frameon=False, ncol=5, loc="upper left", bbox_to_anchor=((B_X0 - off) / W_MM, leg_top / H_FIG),
                      bbox_transform=fig.transFigure, handlelength=1.4, handleheight=0.9, columnspacing=0.8,
                      borderaxespad=0, borderpad=0)
    return fig, ax, axB, xl, yl, texts, legA, legB


def ticklabels(axB):
    """the tick labels matplotlib draws: those inside the axis limits"""
    (a0, a1), (b0, b1) = axB.get_xlim(), axB.get_ylim()
    return [t for t in axB.get_xticklabels() if t.get_text() and a0 - 1e-9 <= t.get_position()[0] <= a1 + 1e-9] + \
           [t for t in axB.get_yticklabels() if t.get_text() and b0 - 1e-9 <= t.get_position()[1] <= b1 + 1e-9]


def ink(fig, axB, texts, legA, legB):
    """the extent of all ink, mm from the figure's bottom left"""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    k = fig.dpi * MM
    bbs = [t.get_window_extent(r) for t in texts] + [legA.get_window_extent(r), legB.get_window_extent(r), axB.get_window_extent(r)]
    bbs += [t.get_window_extent(r) for t in ticklabels(axB) + [axB.xaxis.label, axB.yaxis.label]]
    return min(b.x0 for b in bbs) / k, max(b.x1 for b in bbs) / k, min(b.y0 for b in bbs) / k, max(b.y1 for b in bbs) / k


# ---- fit: a and b fill the 180 mm less 1 mm on each side; 1 mm above and below the ink -------------------------------------
A_X0, A_W, BOTTOM, H_FIG = 12.0, 100.0, 20.0, 130.0
for it in range(8):
    fig, ax, axB, xl, yl, texts, legA, legB = build(A_X0, A_W, BOTTOM, H_FIG)
    x0, x1, y0, y1 = ink(fig, axB, texts, legA, legB)
    plt.close(fig)
    if max(abs(x0 - EDGE), abs(x1 - (W_MM - EDGE)), abs(y0 - EDGE), abs(y1 - (H_FIG - EDGE))) < 0.02:
        break
    A_W += ((W_MM - 2 * EDGE) - (x1 - x0)) / (1 + B_OF_A)
    A_X0 += EDGE - x0
    d = EDGE - y0
    BOTTOM += d
    H_FIG = y1 + d + EDGE
fig, ax, axB, xl, yl, texts, legA, legB = build(A_X0, A_W, BOTTOM, H_FIG)
x0, x1, y0, y1 = ink(fig, axB, texts, legA, legB)
A_H = A_W / ASPECT_A
print(f"\n  layout: 180 x {H_FIG:.1f} mm (fit in {it + 1} passes); panel a {A_W:.1f} x {A_H:.1f} mm at x {A_X0:.1f}; "
      f"panel b {B_OF_A * A_W:.1f} x {A_H:.1f} mm at x {axB.get_position().x0 * W_MM:.1f}; "
      f"ink x {x0:.2f}-{x1:.2f} mm, y {y0:.2f}-{y1:.2f} mm")

# ---- checks ---------------------------------------------------------------------------------------------------------------------
fig.canvas.draw()
r = fig.canvas.get_renderer()
px = MM * fig.dpi
print("\n  checks")
allt = list(texts) + [xl, yl] + list(legA.get_texts()) + list(legB.get_texts()) + ticklabels(axB)
bbs = [t.get_window_extent(r) for t in allt]
fb = fig.bbox
check("every text inside the figure, at least 1 mm from its edges (0.05 mm tolerance)",
      all(b.x0 >= fb.x0 + 0.95 * px and b.x1 <= fb.x1 - 0.95 * px and b.y0 >= fb.y0 + 0.95 * px and b.y1 <= fb.y1 - 0.95 * px for b in bbs))
ov = [(allt[i].get_text(), allt[j].get_text()) for i in range(len(bbs)) for j in range(i + 1, len(bbs)) if bbs[i].overlaps(bbs[j])]
check("no two texts overlap", not ov, f"{ov[:3]}" if ov else "")
blocks = [p.get_window_extent(r) for p in ax.patches if type(p) is plt.Rectangle]
check("no text on a block of a or on b's plot area", not any(b.overlaps(q) for b in bbs for q in blocks + [axB.get_window_extent(r)]))
_gap = (min(axB.get_window_extent(r).x0, yl.get_window_extent(r).x0, *(t.get_window_extent(r).x0 for t in ticklabels(axB)))
        - max(t.get_window_extent(r).x1 for t in texts if t.axes is ax)) / px
check("panel b right of panel a's ink, at least 4 mm apart", _gap >= 4.0, f"{_gap:.1f} mm")
la, lb_ = legA.get_window_extent(r), legB.get_window_extent(r)
check("both keys in one row below both panels", abs(la.y1 - lb_.y1) < 0.5 * px and
      max(la.y1, lb_.y1) < min(ax.get_window_extent(r).y0, xl.get_window_extent(r).y0))
sizes = {round(t.get_fontsize(), 2) for t in allt}
check("type 7 pt; 6 pt only for the counts beside the blocks and the tick labels; nothing smaller", sizes <= {FS, FS_SMALL},
      f"{sorted(sizes)}")
check("180 mm wide, at most 170 mm high", abs(fig.get_size_inches()[0] / MM - W_MM) < 1e-6 and H_FIG <= H_MAX, f"180 x {H_FIG:.1f} mm")
stop()

# ---- write: PNG and PDF ---------------------------------------------------------------------------------------------------
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
PDF = os.path.splitext(OUT)[0] + ".pdf"
fig.savefig(OUT, dpi=DPI, facecolor="white")
fig.savefig(PDF, dpi=DPI, facecolor="white", metadata={"CreationDate": None})
print(f"\n  wrote {OUT} and {PDF} (180 x {H_FIG:.1f} mm)")
