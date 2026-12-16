#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The core CKM themes by CKM stage as a table of shaded cells: one row per core theme, one column
per stage, each cell holding the theme's share of the stage's clustered needs in percent, and a
row of all core themes together below.
The shares are formed from the counts per theme and stage of analysis/20_logistics_and_movers.py,
on 114 themes; the core themes are the rows of relevance "core". Rows are ordered by the share at
stage 4. A cell prints its share rounded once to two decimals, the row of all core themes to one;
the shade is computed from the unrounded share.
The rows of the themes share one logarithmic scale: white at 0.3 percent or less, the CKM colour
at 1.5 percent, its deeper tone at 4 percent. The row of all core themes has a linear scale of
its own from 0 to 20 percent and is not on the colour bar. Digits are white where that contrasts
more with the cell than the text colour does.
The figure is 180 mm wide; type is 7 pt in Arial, Helvetica, Liberation Sans or Arimo, whichever
is installed first. The run stops if a share lies above its scale or a text lies outside the
figure.
Inputs:
  --themes  the table written by analysis/20_logistics_and_movers.py (its --out)
Output:
  --out     PNG at 600 dpi; a PDF with the same name beside it, the fonts embedded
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
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

parser = argparse.ArgumentParser(description="The core CKM themes by CKM stage.")
parser.add_argument("--themes", required=True,
                    help="table written by analysis/20_logistics_and_movers.py")
parser.add_argument("--out", required=True, help="output PNG; the PDF is written beside it")
args = parser.parse_args()

# ---- the values: counts per theme and stage, shares of the stage's clustered needs -------------
STAGES = ["Stage 0", "Stage 1", "Stage 2", "Stage 3", "Stage 4"]
NCOL = [f"n_Stage_{s}" for s in range(5)]
T = pd.read_csv(args.themes)
NEEDS = T[NCOL].sum().to_numpy(dtype=float)                 # clustered needs per stage
core = T[T.relevance == "core"]
N = core[NCOL].to_numpy(dtype=float)
order = np.argsort(-(N[:, 4] / NEEDS[4]), kind="stable")
NAMES = [str(core.name.iloc[i]) for i in order]
N = N[order]
M = 100 * N / NEEDS                                         # unrounded shares, %
TOTAL = 100 * N.sum(0) / NEEDS                              # the core themes together, %
R = len(NAMES)

# ---- house palette, scales and type ------------------------------------------------------------
C_TEXT, C_MUTED, C_LINE, C_CKM = "#1A1A1A", "#5A6470", "#C8CDD3", "#9E3D2E"
C_DEEP = "#5F251C"
FS, DPI = 7.0, 600
V_LO, V_CKM, V_HI = 0.3, 1.5, 4.0                           # the themes' logarithmic scale, %
T_HI = 20.0                                                 # all core themes: linear, 0 to T_HI %
TICKS = [0.3, 0.5, 1, 2, 4]
if M.max() >= V_HI or TOTAL.max() >= T_HI:
    sys.exit("a share lies above its scale")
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
cmap = LinearSegmentedColormap.from_list(
    "ckm", [(0.0, "#FFFFFF"), (float(np.log(V_CKM / V_LO) / np.log(V_HI / V_LO)), C_CKM),
            (1.0, C_DEEP)])


def pos(v):
    """Place of a share on the logarithmic scale, 0 (white) to 1 (the deeper tone)."""
    return float(np.clip(np.log(v / V_LO) / np.log(V_HI / V_LO), 0.0, 1.0))


def lum(rgb):
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb[:3]]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ink(p):
    """White digits where they contrast more with the cell than the text colour does."""
    L = lum(cmap(p))
    dark = lum((0.102, 0.102, 0.102))
    return "#FFFFFF" if 1.05 / (L + 0.05) > (L + 0.05) / (dark + 0.05) else C_TEXT


# ---- layout, millimetres from the top-left corner ----------------------------------------------
W_MM = 180.0
X_LAB, X0, CW = 49.5, 51.5, 22.5                            # labels end, first cell, cell width
ROW, Y_HEAD, Y0 = 4.8, 3.4, 6.2                             # row height, header centre, first row
GAP = 0.3                                                   # white between cells
Y_TOT = Y0 + R * ROW + 1.6                                  # the row of all core themes: its top
TOT_H = 6.4                                                 # and its height
H_MM = Y_TOT + TOT_H + 1.2
X_BAR, BAR_W = X0 + 5 * CW + 3.0, 2.4                       # colour bar
MM = 1 / 25.4
fig = plt.figure(figsize=(W_MM * MM, H_MM * MM))
ax = fig.add_axes([0, 0, 1, 1])
ax.axis("off")


def cell(x, y, h, p):
    ax.add_patch(Rectangle((x + GAP / 2, y + GAP / 2), CW - GAP, h - GAP, facecolor=cmap(p),
                           edgecolor="none"))


texts = []
for j, s in enumerate(STAGES):
    texts.append(ax.text(X0 + (j + 0.5) * CW, Y_HEAD, s, ha="center", va="center"))
for i, name in enumerate(NAMES):
    y = Y0 + i * ROW
    texts.append(ax.text(X_LAB, y + ROW / 2, name, ha="right", va="center"))
    for j in range(5):
        cell(X0 + j * CW, y, ROW, pos(M[i, j]))
        ax.text(X0 + (j + 0.5) * CW, y + ROW / 2, f"{M[i, j]:.2f}", ha="center", va="center",
                color=ink(pos(M[i, j])))
WORD = {12: "twelve"}.get(R, str(R))
texts.append(ax.text(X_LAB, Y_TOT + TOT_H / 2, f"All {WORD} core themes", ha="right",
                     va="center", fontweight="bold"))
for j in range(5):
    pt = float(TOTAL[j] / T_HI)
    cell(X0 + j * CW, Y_TOT, TOT_H, pt)
    ax.text(X0 + (j + 0.5) * CW, Y_TOT + TOT_H / 2, f"{TOTAL[j]:.1f}", ha="center", va="center",
            fontweight="bold", color=ink(pt))
# the colour bar of the themes' scale, beside their rows; its name starts on the header line
BAR_Y0, BAR_Y1 = Y_HEAD + 6.4, Y0 + R * ROW - GAP / 2
ax.imshow(np.linspace(1, 0, 256)[:, None], cmap=cmap, vmin=0, vmax=1, aspect="auto",
          extent=(X_BAR, X_BAR + BAR_W, BAR_Y1, BAR_Y0))
ax.add_patch(Rectangle((X_BAR, BAR_Y0), BAR_W, BAR_Y1 - BAR_Y0, facecolor="none",
                       edgecolor=C_LINE, lw=0.5))
for t in TICKS:
    yt = BAR_Y1 - pos(t) * (BAR_Y1 - BAR_Y0)
    ax.plot([X_BAR + BAR_W, X_BAR + BAR_W + 0.9], [yt, yt], color=C_MUTED, lw=0.5,
            solid_capstyle="butt")
    texts.append(ax.text(X_BAR + BAR_W + 1.5, yt, ("≤ " if t == V_LO else "") + f"{t:g}",
                         ha="left", va="center", color=C_MUTED))
texts.append(ax.text(X_BAR, Y_HEAD, "Share (%),", ha="left", va="center", color=C_MUTED))
texts.append(ax.text(X_BAR, Y_HEAD + 3.1, "log scale", ha="left", va="center", color=C_MUTED))
ax.set_xlim(0, W_MM)
ax.set_ylim(H_MM, 0)
fig.canvas.draw()
inv = ax.transData.inverted()
for t in texts:
    b = inv.transform(t.get_window_extent().corners())
    if not (b[:, 0].min() >= 1.0 - 1e-6 and b[:, 0].max() <= W_MM - 1.0 + 1e-6
            and b[:, 1].min() >= 0.8 and b[:, 1].max() <= H_MM - 0.8):
        sys.exit(f"text outside the figure: {t.get_text()!r}")
fig.savefig(args.out, dpi=DPI)
fig.savefig(args.out.rsplit(".", 1)[0] + ".pdf", dpi=DPI)
print(f"  wrote {args.out} and the PDF beside it: {W_MM:.0f} x {H_MM:.1f} mm, font {FONT}")
print("  printed values, rows by the share at stage 4:")
for name, row in zip(NAMES, M):
    print(f"    {name:<44}" + "  ".join(f"{x:.2f}" for x in row))
print(f"    {'All ' + WORD + ' core themes':<44}" + "  ".join(f"{x:.1f}" for x in TOTAL))
