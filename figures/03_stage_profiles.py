#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The need profile of each CKM stage: the landscape of needs drawn once per stage, the same points
in every panel, with the strength of colour set by how frequent a theme is at that stage.
Every panel draws the sample of figures/02_landscape.py, 600,000 of the clustered distinct need
texts (seed 20260527), each in the colour of its family; the geometry is identical in the five
panels. A theme's weight at a stage is its share of the stage's clustered needs divided by its
share of all clustered needs, on a logarithmic scale: a theme as frequent as across all stages
(ratio 1) is drawn in the reference gray, above 1 its colour runs from that gray to the full
family colour at 1.3 times or more, below 1 the gray lightens to a light gray at 1/1.3 or less.
The points of the themes with the highest weight are drawn last, on top.
The shares are formed from the counts per theme and stage of analysis/20_logistics_and_movers.py,
on 114 themes; the two GLP-1 clusters of the map are one theme there and both take its weight.
Two rows of three panels at 180 mm: stages 0, 1 and 2, then stages 3 and 4 and the key, which
lists the families in order of size and carries the colour bar of the scale. The point size gives
the same ink per area of data as figures/02_landscape.py. Type is 7 pt, the counts and the key's
small print 6 pt, in Arial, Helvetica, Liberation Sans or Arimo, whichever is installed first.
Inputs:
  --layout    the two-dimensional layout written by 01_umap_2d.py (its --out-layout)
  --unique    the --out-unique of heard/24_final_clustering.py, one row per distinct text
  --families  family assignment (CSV)
  --themes    the table written by analysis/20_logistics_and_movers.py (its --out)
Output:
  --out       PNG at 600 dpi; a PDF with the same name beside it, the fonts embedded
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
import pyarrow.parquet as pq
from matplotlib import font_manager
from matplotlib.colors import to_rgb
from matplotlib.patches import Rectangle

parser = argparse.ArgumentParser(description="The need profile of each CKM stage.")
parser.add_argument("--layout", required=True, help="--out-layout of 01_umap_2d.py")
parser.add_argument("--unique", required=True,
                    help="--out-unique of heard/24_final_clustering.py")
parser.add_argument("--families", required=True, help="family assignment (CSV)")
parser.add_argument("--themes", required=True,
                    help="table written by analysis/20_logistics_and_movers.py")
parser.add_argument("--out", required=True, help="output PNG; the PDF is written beside it")
args = parser.parse_args()

SEED, N_PLOT = 20260527, 600_000
FOLD = 1.3                                                  # full colour at FOLD times or more
STAGES = ["Stage_0", "Stage_1", "Stage_2", "Stage_3", "Stage_4"]
PAL = {"MEDICATION therapy": "#A6192E", "MEDICATION supply": "#D4736B",
       "DIAGNOSTICS laboratory": "#2C6E8F", "DIAGNOSTICS imaging": "#7FB3C8",
       "ACCESS to care": "#E0A33E", "ADMINISTRATION and coverage": "#8A6D3B",
       "SYMPTOMS and conditions": "#9AA1A9",
       "SCREENING and prevention": "#6C7ED5", "PROCEDURES and interventions": "#7A5C8F",
       "MONITORING, DEVICES and self-management": "#C75D3C",
       "REPRODUCTIVE and sexual health": "#C48BB0",
       "COVID-19": "#1F1F1F", "TREATMENT planning and urgent concerns": "#841855"}
C_TEXT, C_MUTED, C_LINE, C_BAR = "#1A1A1A", "#5A6470", "#C8CDD3", "#A6192E"
GREY, A_GREY, A_FULL = "#B9BFC7", 0.55, 1.0                 # a theme at ratio 1; at full colour
GREY_LO, A_LO = "#E3E6E9", 0.55                             # a theme at 1/FOLD or less
FS, FS_SMALL, DPI = 7.0, 6.0, 600
W_MM, EDGE, GAP, HEAD = 180.0, 1.0, 3.0, 4.2                # mm; HEAD: the line above a panel
ASPECT, MARGIN = 6.80 / 6.08, 0.01                          # the map's box and margin
REF_S, REF_MAP_IN2 = 0.6, 6.80 * 6.08                       # point size and map box of 02
MM = 1 / 25.4

# ---- families, and the counts per theme and stage ----------------------------------------------
fam = pd.read_csv(args.families)
if not set(fam.family) <= set(PAL):
    sys.exit(f"family without a colour: {sorted(set(fam.family) - set(PAL))}")
mov = pd.read_csv(args.themes)
ncol = [f"n_{s}" for s in STAGES]
tot = mov[ncol].sum().to_numpy(dtype=float)
row_of = {int(c): i for i, c in enumerate(mov["cluster"])}
glp = [i for i, n in enumerate(mov["name"]) if str(n).startswith("GLP-1")]
missing = [int(c) for c in fam.cluster if int(c) not in row_of]
if missing and (len(glp) != 1 or not all(
        str(fam.set_index("cluster")["name"][c]).startswith("GLP-1") for c in missing)):
    sys.exit(f"clusters without a theme in --themes: {missing}")
for c in missing:
    row_of[c] = glp[0]
Nc = mov[ncol].to_numpy(dtype=float)
share = {c: 100 * Nc[i] / tot for c, i in row_of.items()}                # % of the stage's needs
overall = {c: 100 * Nc[i].sum() / tot.sum() for c, i in row_of.items()}  # % of all clustered needs
W = {c: np.clip(np.log(np.maximum(share[c], 1e-9) / overall[c]) / np.log(FOLD), -1, 1)
     for c in row_of}                                       # -1 at 1/FOLD, 0 at 1, +1 at FOLD
c2f = fam.set_index("cluster").family.to_dict()

# ---- the points: the sample of the landscape figure --------------------------------------------
xy = np.load(args.layout, mmap_mode="r")
lab = pq.read_table(args.unique, columns=["cluster"]).column(0).to_pandas().to_numpy()
if xy.shape != (len(lab), 2):
    sys.exit(f"layout {xy.shape} does not match {len(lab):,} distinct texts")
keep = np.flatnonzero(lab >= 0)
rng = np.random.default_rng(SEED)
sel = rng.choice(keep, size=min(N_PLOT, len(keep)), replace=False)
sel.sort()
pts = np.asarray(xy[sel])
pc = lab[sel].astype(int)
if not set(np.unique(pc)) <= set(c2f):
    sys.exit("a drawn point's cluster is not in the family file")
base = np.array([to_rgb(PAL[c2f[c]]) for c in pc])
print(f"  {len(keep):,} clustered distinct texts, drawing {len(sel):,} in every panel")
xlo, xhi, ylo, yhi = pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max()
dx, dy = (xhi - xlo) * MARGIN, (yhi - ylo) * MARGIN

# ---- font and layout ---------------------------------------------------------------------------
FONT_PREFIX = {"Arial": ("Arial", "arial"), "Helvetica": ("Helvetica",),
               "Liberation Sans": ("LiberationSans-",), "Arimo": ("Arimo",)}
FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
             os.path.expanduser("~/.local/share/fonts")]


def pick_font():
    """Arial, Helvetica, Liberation Sans, Arimo - the first one installed; if matplotlib's font
    cache misses a family, its files are looked up in the system font folders and registered."""
    for name in ("Arial", "Helvetica", "Liberation Sans", "Arimo"):
        try:
            font_manager.findfont(font_manager.FontProperties(family=name),
                                  fallback_to_default=False)
            return name
        except ValueError:
            pass
        files = sorted({p for d in FONT_DIRS
                        for p in glob.glob(os.path.join(d, "**", "*"), recursive=True)
                        if os.path.basename(p).startswith(FONT_PREFIX[name])
                        and p.lower().endswith((".ttf", ".otf", ".ttc"))})
        for p in files:
            font_manager.fontManager.addfont(p)
        if files:
            try:
                font_manager.findfont(font_manager.FontProperties(family=name),
                                      fallback_to_default=False)
                return name
            except ValueError:
                continue
    sys.exit("none of Arial, Helvetica, Liberation Sans, Arimo is installed")


FONT = pick_font()
plt.rcParams.update({"font.family": FONT, "font.size": FS, "text.color": C_TEXT,
                     "pdf.fonttype": 42, "ps.fonttype": 42, "figure.facecolor": "white",
                     "savefig.facecolor": "white", "savefig.bbox": None})
NR, NCOL = 2, 3
PW = (W_MM - 2 * EDGE - (NCOL - 1) * GAP) / NCOL
PH = PW / ASPECT
H_MM = 2 * EDGE + NR * (HEAD + PH) + (NR - 1) * GAP
S_PT2 = REF_S * (PW * PH * MM * MM / (1 + 2 * MARGIN) ** 2) / (REF_MAP_IN2 / 1.1 ** 2)
CELL = {1: (0, 0), 2: (0, 1), 3: (0, 2), 4: (1, 0), 5: (1, 1), 0: (1, 2)}   # 0: the key
order = fam.groupby("family").n_questions.sum().sort_values(ascending=False)
G3, GLO3 = np.array(to_rgb(GREY)), np.array(to_rgb(GREY_LO))


def box(k):
    """Panel k (0 the key, 1 to 5 the stages 0 to 4): left and top of its map box, in mm."""
    r, c = CELL[k]
    return EDGE + c * (PW + GAP), EDGE + r * (HEAD + PH + GAP) + HEAD


def rgba(w):
    """Colour and opacity for weights w (one column, -1 to 1) and the colours they run to."""
    up, dn = np.clip(w, 0, 1), np.clip(-w, 0, 1)
    return up, G3 + (GLO3 - G3) * dn, A_GREY + (A_LO - A_GREY) * dn


fig = plt.figure(figsize=(W_MM * MM, H_MM * MM))
bg = fig.add_axes([0, 0, 1, 1])
bg.axis("off")
bg.set_xlim(0, W_MM)
bg.set_ylim(H_MM, 0)
for s in range(5):
    x, y = box(s + 1)
    head = bg.text(x, y - HEAD / 2, f"Stage {s}", ha="left", va="center", fontweight="bold")
    bg.annotate(f"{int(tot[s]):,} clustered needs", xy=(1, 0.5), xycoords=head, xytext=(5, 0),
                textcoords="offset points", ha="left", va="center", color=C_MUTED,
                fontsize=FS_SMALL)
    ax = fig.add_axes([x / W_MM, 1 - (y + PH) / H_MM, PW / W_MM, PH / H_MM])
    ax.axis("off")
    ax.set_xlim(xlo - dx, xhi + dx)
    ax.set_ylim(ylo - dy, yhi + dy)
    w = np.array([W[c][s] for c in pc])
    o = np.argsort(w, kind="stable")
    up, lo_rgb, lo_a = rgba(w[o][:, None])
    high = w[o][:, None] >= 0
    col = np.concatenate([np.where(high, G3 + (base[o] - G3) * up, lo_rgb),
                          np.where(high, A_GREY + (A_FULL - A_GREY) * up, lo_a)], axis=1)
    ax.scatter(pts[o, 0], pts[o, 1], s=S_PT2, c=col, edgecolor="none", rasterized=True)
# the key: the families, and the scale of the colour's strength
x, y = box(0)
bg.text(x, y - HEAD / 2, "Families", ha="left", va="center", fontweight="bold")
line = min(3.3, (PH - 16.5) / len(order))
for i, f in enumerate(order.index):
    yy = y + 1.6 + i * line
    bg.add_patch(plt.Circle((x + 1.2, yy), 0.95, facecolor=PAL[f], edgecolor="none"))
    bg.text(x + 3.4, yy, f, ha="left", va="center")
yk = y + 1.6 + len(order) * line + 2.6
bg.text(x, yk, "Relative frequency at the stage", ha="left", va="center", fontweight="bold")
bw = min(PW - 2.0, 44.0)
g = np.linspace(-1, 1, 256)[:, None]
up, lo_rgb, lo_a = rgba(g)
bar = np.concatenate([np.where(g >= 0, G3 + (np.array(to_rgb(C_BAR)) - G3) * up, lo_rgb),
                      np.where(g >= 0, A_GREY + (A_FULL - A_GREY) * up, lo_a)], axis=1)[None]
bg.imshow(bar, aspect="auto", extent=(x, x + bw, yk + 4.6, yk + 2.6))
bg.add_patch(Rectangle((x, yk + 2.6), bw, 2.0, facecolor="none", edgecolor=C_LINE, lw=0.5))
for xx, t, ha in ((x, f"≤{1 / FOLD:.2f}", "left"), (x + bw / 2, "1", "center"),
                  (x + bw, f"≥{FOLD:g}", "right")):
    bg.plot([xx, xx], [yk + 4.6, yk + 5.4], color=C_MUTED, lw=0.5, solid_capstyle="butt",
            clip_on=False)
    bg.text(xx, yk + 7.4, t, ha=ha, va="center", color=C_MUTED, fontsize=FS_SMALL)
bg.text(x, yk + 10.2, "share at the stage / share across stages 0–4 (log scale)", ha="left",
        va="center", color=C_MUTED, fontsize=FS_SMALL)
bg.set_xlim(0, W_MM)
bg.set_ylim(H_MM, 0)
fig.savefig(args.out.rsplit(".", 1)[0] + ".pdf", dpi=DPI)
fig.savefig(args.out, dpi=DPI)
print(f"  wrote {args.out} and the PDF beside it: {W_MM:.1f} x {H_MM:.1f} mm, panel "
      f"{PW:.1f} x {PH:.1f} mm, font {FONT}")
wm = np.array([W[c] for c in sorted(row_of)])
print("  themes at 1/%g or less / at %g or more, stages 0 to 4: " % (FOLD, FOLD)
      + "  ".join(f"{int((wm[:, s] <= -1).sum())}/{int((wm[:, s] >= 1).sum())}" for s in range(5)))
