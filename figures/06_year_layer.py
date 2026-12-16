#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The year-layered staging of one person: a row of calendar-year cells coloured by the CKM stage
assigned at that year's 31 December anchor, the 24-month lookback drawn for one anchor, and a
timeline of portal messages below, each coloured by the stage of its year; one message is
highlighted with an arrow into its year's cell.

The person is constructed for illustration: the stages are typed in (two years at stage 0,
three at stage 1, four at stage 2, four at stage 3 and five at stage 4), nine message dates are
drawn uniformly at random with a fixed seed, and the highlighted message is set in the anchor
year. No data is read.

The figure is 180 mm wide; type is 7 pt in Liberation Sans or Arimo. A year's cell runs from its
1 January (left edge) to its 31 December (right edge); the double arrow of the lookback runs
exactly from 1 January of the year before the anchor year to the anchor. The cells show the
stage as "Stage n" at 6 pt if at least 0.5 mm stay free on both sides, else the digit alone. The
run stops if a text overlaps another, a line crosses a text, or the arrows miss their marks.

Output:
  --out  PNG at 600 dpi; a PDF with the same name beside it, all vector, the fonts embedded
"""
import argparse
import glob
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.patches import Polygon, Rectangle

parser = argparse.ArgumentParser(description="The year-layered staging of one constructed person.")
parser.add_argument("--out", required=True, help="output PNG; the PDF is written beside it")
args = parser.parse_args()

OUT = args.out

# ---- the constructed person ------------------------------------------------------------------------------------------
YEARS = list(range(2009, 2027))
TRAJ = [0] * 2 + [1] * 3 + [2] * 4 + [3] * 4 + [4] * 5
ANCHOR_I = 11                                    # 2020: the year whose anchor and lookback are drawn
MSG_I = 11.45                                    # the highlighted message, sent in 2020
MSG_SEED, N_MSG = 20260527, 9

# ---- colours ------------------------------------------------------------------------------------------------------------
C_TEXT, C_MUTED, C_LINE, C_ACCENT = "#1A1A1A", "#5A6470", "#C8CDD3", "#A6192E"
C_STAGE = {0: "#4E9E8F", 1: "#E0A33E", 2: "#C75D3C", 3: "#9E3D2E", 4: "#5E1A20"}

# ---- the texts -------------------------------------------------------------------------------------------------------------
T_LOOK = "24-month lookback"
T_SUB = ["laboratory values, vital signs and medications are looked back over two years;", "diagnoses accumulate"]
T_ANCHOR = f"31 Dec {YEARS[ANCHOR_I]} anchor"
T_MSG = f"a message sent in {YEARS[ANCHOR_I]} is analyzed at that year's stage"
T_ROW_STAGE, T_ROW_MSG = "CKM stage", ["Portal", "messages"]

# ---- print size --------------------------------------------------------------------------------------------------------------
MM = 1 / 25.4
W_MM, EDGE, GAP_L = 180.0, 1.0, 3.0
FS, FS_CELL, DPI = 7.0, 6.0, 600
LM = FS * 1.2 * 25.4 / 72                        # one 7-pt line, mm
CELL_FRAC = 0.96                                 # a cell's width in its year (the rest is the white gap)
H_PER_P = 2.530                                  # cell height per year width (33.19 / 13.12 mm)
HEAD_L, HEAD_W = 1.4, 1.2                        # arrowheads, mm
LW_ARROW, LW_DROP, LW_TIMELINE, LW_SEP, LW_RING = 1.5, 1.2, 1.2, 1.6, 1.1     # pt, all at least 1
FAIL = []


def check(lab, ok, detail=""):
    if not ok:
        FAIL.append(lab)
    print(f"    {lab:<84}{'ok' if ok else '*** FAILS ***'}  {detail}", flush=True)


# ---- font --------------------------------------------------------------------------------------------------------------------
FONT_PREFIX = {"Liberation Sans": ("LiberationSans-",), "Arimo": ("Arimo",)}
FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts")]


def pick_font():
    """Liberation Sans, else Arimo (its metric twin); registered from the system font folders if matplotlib's cache misses it"""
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
plt.rcParams.update({"font.family": FONT, "font.size": FS, "pdf.fonttype": 42, "ps.fonttype": 42,
                     "figure.facecolor": "white", "savefig.facecolor": "white"})

fig = plt.figure(figsize=(W_MM * MM, 80 * MM))
_r = fig.canvas.get_renderer()


def w_mm(s, size, bold=False, italic=False):
    t = fig.text(0, 0, s, fontsize=size, fontweight="bold" if bold else "normal", style="italic" if italic else "normal")
    w = t.get_window_extent(_r).width / fig.dpi / MM
    t.remove()
    return w


# ---- horizontal: the left labels, then 18 years as wide as the figure allows ----------------------------------------------
X0 = EDGE + max(w_mm(T_ROW_STAGE, FS, True), *(w_mm(s, FS, True) for s in T_ROW_MSG)) + GAP_L     # left edge of 2009
P_TIMELINE = (W_MM - EDGE - X0) / len(YEARS)                                   # the timeline runs to the end of 2026
P_MSG = (W_MM - EDGE - X0 - w_mm(T_MSG, FS, italic=True)) / (MSG_I + 0.18)    # the message line ends inside the figure
P = np.floor(100 * min(P_TIMELINE, P_MSG)) / 100                              # mm per year, to 0.01 mm
CELL_W = CELL_FRAC * P
W_STAGE6 = max(w_mm(f"Stage {s}", FS_CELL, True) for s in C_STAGE)
AIR6 = (CELL_W - W_STAGE6) / 2
CELL_FULL = AIR6 >= 0.5                                                        # "Stage n" at 6 pt only with 0.5 mm air
print(f"\n  horizontal: years from x {X0:.2f} mm, {P:.2f} mm per year ({'the message line' if P_MSG < P_TIMELINE else 'the timeline'} "
      f"limits it: {P_MSG:.2f} / {P_TIMELINE:.2f}); cells {CELL_W:.2f} mm wide")
print(f"    'Stage n' bold at 6 pt: {W_STAGE6:.2f} mm wide, {AIR6:.2f} mm free on each side -> "
      f"{'Stage n at 6 pt' if CELL_FULL else 'the digit alone, bold 7 pt (needs 0.5 mm)'}")
SUB = T_SUB


def xu(u):                                                                     # year units -> mm
    return X0 + u * P


# ---- vertical (mm from the top): the proportions scaled with the year width --------------------------------------------
H_CELL = H_PER_P * P
Y_LOOK = EDGE + LM / 2                                                         # centre of "24-month lookback"
Y_SUB = [Y_LOOK + LM * (k + 1) for k in range(len(SUB))]
Y_ARROW = Y_SUB[-1] + LM / 2 + 2.0
Y_CELL_T = Y_ARROW + 0.36 * H_CELL                                             # the arrow 0.36 cell heights above the cells
Y_CELL_B = Y_CELL_T + H_CELL
Y_YEAR_T = Y_CELL_B + 2.4                                                      # room for the message arrowhead above the years
Y_MSGTXT = Y_YEAR_T + LM + 0.8 + LM / 2
Y_TL = Y_CELL_B + 0.62 * H_CELL                                                # the timeline 0.62 cell heights below the cells
H_FIG = Y_TL + LM + EDGE                                                       # the two-line row label is the lowest ink
fig.set_size_inches(W_MM * MM, H_FIG * MM)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W_MM)
ax.set_ylim(H_FIG, 0)                                                          # data units are mm from the top left
ax.axis("off")
print(f"  vertical: figure 180 x {H_FIG:.1f} mm; cells {H_CELL:.1f} mm high at y {Y_CELL_T:.1f}-{Y_CELL_B:.1f}; "
      f"lookback arrow at y {Y_ARROW:.1f}; timeline at y {Y_TL:.1f}; lookback note in {len(SUB)} line(s)")

TEXTS, SMALL = [], []


def txt(x, y, s, size=FS, **kw):
    t = ax.text(x, y, s, fontsize=size, **kw)
    TEXTS.append(t)
    return t


# ---- the stage row ----------------------------------------------------------------------------------------------------------
for i, (yr, st) in enumerate(zip(YEARS, TRAJ)):
    ax.add_patch(Rectangle((xu(i), Y_CELL_T), CELL_W, H_CELL, facecolor=C_STAGE[st], edgecolor="none", lw=0, zorder=1))
    if CELL_FULL:
        SMALL.append(txt(xu(i) + CELL_W / 2, (Y_CELL_T + Y_CELL_B) / 2, f"Stage {st}", FS_CELL, ha="center", va="center",
                         fontweight="bold", color="white", zorder=3))
    else:
        txt(xu(i) + CELL_W / 2, (Y_CELL_T + Y_CELL_B) / 2, f"{st}", FS, ha="center", va="center", fontweight="bold",
            color="white", zorder=3)
    txt(xu(i) + CELL_W / 2, Y_YEAR_T, str(yr), ha="center", va="top", color=C_MUTED)
for i in range(1, len(TRAJ)):
    if TRAJ[i] != TRAJ[i - 1]:
        ax.plot([xu(i) - 0.02 * P] * 2, [Y_CELL_T, Y_CELL_B], color="white", lw=LW_SEP, zorder=2)
txt(X0 - GAP_L, (Y_CELL_T + Y_CELL_B) / 2, T_ROW_STAGE, ha="right", va="center", fontweight="bold", color=C_TEXT)


# ---- the 24-month lookback: a double arrow from 1 Jan 2019 to 31 Dec 2020, tips exactly there (filled heads, no stroke) --
def head(x_tip, y, direction):
    """a filled arrowhead whose tip is exactly at (x_tip, y); direction -1 points left, +1 right, -2 points up"""
    if direction in (-1, 1):
        b = x_tip - direction * HEAD_L
        return Polygon([(x_tip, y), (b, y - HEAD_W / 2), (b, y + HEAD_W / 2)], closed=True, lw=0, zorder=4)
    return Polygon([(x_tip, y), (x_tip - HEAD_W / 2, y + HEAD_L), (x_tip + HEAD_W / 2, y + HEAD_L)], closed=True, lw=0, zorder=4)


X_LB0, X_LB1 = xu(ANCHOR_I - 1), xu(ANCHOR_I - 1 + 1 + CELL_FRAC)     # 1 Jan 2019 = left edge of 2019; 31 Dec 2020 = right edge of 2020
ax.plot([X_LB0 + HEAD_L * 0.9, X_LB1 - HEAD_L * 0.9], [Y_ARROW] * 2, color=C_ACCENT, lw=LW_ARROW, solid_capstyle="butt", zorder=3)
H_L, H_R = head(X_LB0, Y_ARROW, -1), head(X_LB1, Y_ARROW, 1)
for h in (H_L, H_R):
    h.set_facecolor(C_ACCENT)
    ax.add_patch(h)
ax.plot([X_LB1, X_LB1], [Y_ARROW, Y_CELL_T], color=C_ACCENT, lw=LW_DROP, ls=":", zorder=3)
txt((X_LB0 + X_LB1) / 2, Y_LOOK, T_LOOK, ha="center", va="center", fontweight="bold", color=C_ACCENT)
for y, s in zip(Y_SUB, SUB):
    txt((X_LB0 + X_LB1) / 2, y, s, ha="center", va="center", style="italic", color=C_MUTED)
txt(X_LB1 + 0.12 * P, (Y_ARROW + Y_CELL_T) / 2, T_ANCHOR, ha="left", va="center", fontweight="bold", color=C_ACCENT)

# ---- the message timeline -------------------------------------------------------------------------------------------------------
ax.plot([xu(0), xu(len(YEARS))], [Y_TL] * 2, color=C_LINE, lw=LW_TIMELINE, solid_capstyle="butt", zorder=1)
rng = np.random.default_rng(MSG_SEED)
MSGS = sorted(rng.uniform(0.5, len(YEARS) - 0.5, N_MSG))
D_PT = 0.194 * P / 25.4 * 72                       # marker diameters relative to the year width
DH_PT = 0.256 * P / 25.4 * 72
for u in MSGS:
    ax.scatter(xu(u), Y_TL, s=D_PT ** 2, color=C_STAGE[TRAJ[min(int(u), len(TRAJ) - 1)]], lw=0, zorder=3)
ax.scatter(xu(MSG_I), Y_TL, s=DH_PT ** 2, color=C_STAGE[TRAJ[ANCHOR_I]], edgecolor=C_TEXT, linewidth=LW_RING, zorder=4)
for k, s in enumerate(T_ROW_MSG):
    txt(X0 - GAP_L, Y_TL + (k - 0.5) * LM, s, ha="right", va="center", fontweight="bold", color=C_TEXT, gid="rowmsg")

# ---- the message-to-stage arrow: from the highlighted message up into the 2020 cell; shaft below the year label, head above it
X_MA = xu(MSG_I)
fig.canvas.draw()
_r = fig.canvas.get_renderer()
_inv = ax.transData.inverted()
_lab2020 = [t for t in TEXTS if t.get_text() == str(YEARS[ANCHOR_I])][0]
_bb = _lab2020.get_window_extent(_r)
_y_lab_bottom = _inv.transform((0, _bb.y0))[1]                  # mm from the top (the y axis is inverted)
r_h = DH_PT / 72 * 25.4 / 2 + LW_RING / 72 * 25.4 / 2
Y_SHAFT0, Y_SHAFT1 = Y_TL - r_h - 0.4, _y_lab_bottom + 0.6
Y_TIP = Y_CELL_B + 0.4
ax.plot([X_MA, X_MA], [Y_SHAFT0, Y_SHAFT1], color=C_TEXT, lw=LW_ARROW, solid_capstyle="butt", zorder=3)
H_UP = head(X_MA, Y_TIP, -2)
H_UP.set_facecolor(C_TEXT)
ax.add_patch(H_UP)
txt(xu(MSG_I + 0.18), Y_MSGTXT, T_MSG, ha="left", va="center", style="italic", color=C_TEXT)

# ---- checks -------------------------------------------------------------------------------------------------------------------------
fig.canvas.draw()
_r = fig.canvas.get_renderer()
px = MM * fig.dpi
print("\n  checks")
bbs = [t.get_window_extent(_r) for t in TEXTS]
fb = fig.bbox
check("every text inside the figure, at least 1 mm from its edges",
      all(b.x0 >= fb.x0 + px - 0.5 and b.x1 <= fb.x1 - px + 0.5 and b.y0 >= fb.y0 + 0.5 * px and b.y1 <= fb.y1 for b in bbs),
      f"right margin {(fb.x1 - max(b.x1 for b in bbs)) / px:.2f} mm")
ov = [(TEXTS[i].get_text(), TEXTS[j].get_text()) for i in range(len(bbs)) for j in range(i + 1, len(bbs)) if bbs[i].overlaps(bbs[j])]
check("no two texts overlap", not ov, f"{ov[:3]}" if ov else "")
cells = [p for p in ax.patches if isinstance(p, Rectangle)]
cell_bbs = [c.get_window_extent(_r) for c in cells]
cell_lab = [t for t in TEXTS if t.get_color() == "white"]
inside = all(any(cb.x0 <= b.x0 and b.x1 <= cb.x1 and cb.y0 <= b.y0 and b.y1 <= cb.y1 for cb in cell_bbs)
             for b in (t.get_window_extent(_r) for t in cell_lab))
check("the cell labels inside their cells; no other text on a cell", inside and
      not any(b.overlaps(cb) for t, b in zip(TEXTS, bbs) if t not in cell_lab for cb in cell_bbs))
if CELL_FULL:
    _air = min(min(b.x0 - cb.x0, cb.x1 - b.x1) for b, cb in ((t.get_window_extent(_r), cell_bbs[k]) for k, t in enumerate(cell_lab))) / px
    check("'Stage n' at 6 pt with at least 0.5 mm free on both sides", _air >= 0.5, f"{_air:.2f} mm")
else:
    check("the cells show the digit alone (6-pt 'Stage n' would leave less than 0.5 mm)", all(t.get_text() in "01234" for t in cell_lab),
          f"{AIR6:.2f} mm would remain")
lines = [ln for ln in ax.lines]
line_px = []
for ln in lines:
    xy = ax.transData.transform(np.column_stack(ln.get_data()))
    line_px.append((ln, xy))
_hit = []
for ln, xy in line_px:
    for t, b in zip(TEXTS, bbs):
        (xa, ya), (xb, yb) = xy[0], xy[-1]
        if ln.get_color() == "white":
            continue
        xs, ys = np.linspace(xa, xb, 200), np.linspace(ya, yb, 200)
        if np.any((xs >= b.x0) & (xs <= b.x1) & (ys >= b.y0) & (ys <= b.y1)):
            _hit.append(t.get_text())
for h in (H_L, H_R, H_UP):
    hb = h.get_window_extent(_r)
    _hit += [t.get_text() for t, b in zip(TEXTS, bbs) if hb.overlaps(b)]
check("no line or arrowhead crosses a text (the message arrow passes under '2020')", not _hit, f"{sorted(set(_hit))}" if _hit else "")
_tipL = min(H_L.get_xy()[:, 0])
_tipR = max(H_R.get_xy()[:, 0])
_c19 = cells[ANCHOR_I - 1].get_x()
_c20 = cells[ANCHOR_I].get_x() + cells[ANCHOR_I].get_width()
check("the lookback arrow runs from 1 Jan 2019 (left edge of the 2019 cell) to 31 Dec 2020 (right edge of the 2020 cell)",
      abs(_tipL - _c19) < 0.005 and abs(_tipR - _c20) < 0.005, f"tips at {_tipL:.3f} / {_tipR:.3f} mm, cells {_c19:.3f} / {_c20:.3f} mm")
check("the anchor's dotted line at 31 Dec 2020", abs(lines[[i for i, ln in enumerate(lines) if ln.get_linestyle() == ":"][0]].get_xdata()[0] - _c20) < 0.005)
check("the message arrow ends in the 2020 cell's column, its tip below the cell",
      cells[ANCHOR_I].get_x() < X_MA < _c20 and 0 < Y_TIP - Y_CELL_B < 1.0, f"x {X_MA:.2f} mm, tip {Y_TIP - Y_CELL_B:.1f} mm below the cell")
_lw = [ln.get_linewidth() for ln in ax.lines] + [LW_RING]
check("every line at least 1 pt", min(_lw) >= 1.0, f"thinnest {min(_lw):.1f} pt")
sizes = {round(t.get_fontsize(), 2) for t in TEXTS}
check("type: 7 pt, the cell labels 6 pt (or the digit at 7 pt)", sizes <= {FS, FS_CELL} and all(t.get_fontsize() == FS_CELL for t in SMALL),
      f"{sorted(sizes)}")
check("figure 180 mm wide, at most 170 mm high", abs(fig.get_size_inches()[0] / MM - W_MM) < 1e-6 and H_FIG <= 170, f"180 x {H_FIG:.1f} mm")
if FAIL:
    sys.exit(f"\n  *** STOP: {FAIL} - nothing written. ***")

# ---- write: PNG and PDF ---------------------------------------------------------------------------------------------------
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
PDF = os.path.splitext(OUT)[0] + ".pdf"
fig.savefig(OUT, dpi=DPI, facecolor="white")
fig.savefig(PDF, dpi=DPI, facecolor="white", metadata={"CreationDate": None})
print(f"\n  wrote {OUT} and {PDF} (180 x {H_FIG:.1f} mm)")
