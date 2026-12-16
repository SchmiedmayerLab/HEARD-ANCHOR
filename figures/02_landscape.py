#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The landscape of needs: the two-dimensional map of the clustered need texts coloured by family,
the families beside it and the ten largest clusters below it.

The map draws a simple random sample of 600,000 of the clustered distinct need texts (seed
20260527), one point per text, every text equally likely however often it occurs; unclustered
texts are not drawn. The points are drawn family by family, the largest family first, at 35
percent opacity, with the point size scaled to the map's area. Right of the map the families are
listed in order of size with their clustered needs, their share of the clustered needs and their
number of clusters; a name that does not fit the column is broken at a word boundary into two
lines. Below the map, in a grey box, the ten largest clusters are listed with their needs and
their share of the clustered needs and of all needs with text.

The map is as wide as the family column beside it and the height of 170 mm allow: the widest
map, in 0.1 mm steps, at which the column fits beside it, is no taller than the map, and the
figure stays within 170 mm. Type is 7 pt, the number and italic lines 6 pt, in Arial, Helvetica,
Liberation Sans or Arimo, whichever is installed first. The run stops if a text overlaps another
or lies outside the figure.

Inputs:
  --layout     the two-dimensional layout written by 01_umap_2d.py (its --out-layout)
  --unique     the unique texts with their cluster, written by heard/24_final_clustering.py
               (its --out-unique)
  --questions  the question table with its cluster, written by heard/24_final_clustering.py
               (its --out-questions); only the count of needs with text is read from it
  --families   the family assignment, one row per cluster with cluster, name, family and
               n_questions (the file described in docs/ANALYSIS.md)
Output:
  --out        PNG at 600 dpi, 180 mm wide; a PDF with the same name beside it, the fonts
               embedded and the map as a raster image
"""
import argparse
import glob
import os
import sys
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from matplotlib import font_manager
from matplotlib.patches import Rectangle

parser = argparse.ArgumentParser(description="The landscape of needs: the map coloured by family.")
parser.add_argument("--layout", required=True,
                    help="two-dimensional layout written by 01_umap_2d.py")
parser.add_argument("--unique", required=True,
                    help="unique texts with their cluster "
                         "(heard/24_final_clustering.py --out-unique)")
parser.add_argument("--questions", required=True,
                    help="question table with its cluster "
                         "(heard/24_final_clustering.py --out-questions)")
parser.add_argument("--families", required=True, help="family assignment (CSV)")
parser.add_argument("--out", required=True, help="output PNG; the PDF is written beside it")
args = parser.parse_args()

XY = args.layout
UNIQ = args.unique
QUESTIONS = args.questions
FAM = args.families
OUT = args.out
H_MAX = 170.0                                   # mm

SEED, N_PLOT = 20260527, 600_000
N_TOP = 10

# ---- colours ----------------------------------------------------------------------------------------------------
PAL = {"MEDICATION therapy": "#A6192E", "MEDICATION supply": "#D4736B",
       "DIAGNOSTICS laboratory": "#2C6E8F", "DIAGNOSTICS imaging": "#7FB3C8",
       "ACCESS to care": "#E0A33E", "ADMINISTRATION and coverage": "#8A6D3B",
       "SYMPTOMS and conditions": "#9AA1A9",
       "SCREENING and prevention": "#6C7ED5", "PROCEDURES and interventions": "#7A5C8F",
       "MONITORING, DEVICES and self-management": "#C75D3C", "REPRODUCTIVE and sexual health": "#C48BB0",
       "COVID-19": "#1F1F1F", "TREATMENT planning and urgent concerns": "#841855"}
C_TEXT, C_MUTED = "#1A1A1A", "#5A6470"
C_BOX, BOX_PAD = "#EEF0F2", 2.0                 # the cluster legend's grey box and its padding (mm)

# ---- geometry and type ------------------------------------------------------------------------------------------------
MM = 1 / 25.4
W_MM = 180.0
FS_MAIN, FS_SMALL, DPI = 7.0, 6.0, 600
REF_MAP_IN2 = 6.80 * 6.08                    # the map box of the reference render, with s = 0.6 pt^2
REF_S, ALPHA = 0.6, 0.35
FAIL = []


def check(lab, ok, detail=""):
    if not ok:
        FAIL.append(lab)
    print(f"    {lab:<76}{'ok' if ok else '*** FAILS ***'}  {detail}", flush=True)


def stop():
    if FAIL:
        sys.exit(f"\n  *** STOP: {FAIL} - nothing written. ***")


# ---- the values ---------------------------------------------------------------------------------------------------------------
print("\n  the values")
fam = pd.read_csv(FAM)
N_CLUST, N_FAM = len(fam), int(fam.family.nunique())
CLUSTERED = int(fam.n_questions.sum())
unknown = sorted(set(fam.family) - set(PAL))
check("every family has a colour", not unknown, f"{unknown}" if unknown else "")
g = fam.groupby("family").agg(q=("n_questions", "sum"), c=("cluster", "size"))
top = fam.nlargest(N_TOP, "n_questions").reset_index(drop=True)
qlab = pq.read_table(QUESTIONS, columns=["cluster"]).column(0).to_numpy()
CORPUS_Q = int((qlab >= -1).sum())              # needs with text: clustered or noise, not -2
print(f"    {N_CLUST} clusters in {N_FAM} families; "
      f"clustered needs {CLUSTERED:,} of {CORPUS_Q:,} with text")
stop()

# ---- the map's points ---------------------------------------------------------------------------------------------------------------
t0 = time.time()
xy = np.load(XY, mmap_mode="r")
lab = pq.read_table(UNIQ, columns=["cluster"]).column(0).to_pandas().to_numpy()
check("one 2-D position per text", xy.shape == (len(lab), 2), f"{xy.shape} / {len(lab):,}")
keep = np.flatnonzero(lab >= 0)                                    # unclustered NOT plotted
stop()
rng = np.random.default_rng(SEED)
sel = rng.choice(keep, size=min(N_PLOT, len(keep)), replace=False)
sel.sort()
pts = np.asarray(xy[sel])
fams = pd.Series(lab[sel]).map(fam.set_index("cluster").family.to_dict()).to_numpy()
print(f"    map: {len(lab):,} distinct texts, {len(keep):,} clustered, plotting {len(sel):,} (seed {SEED}) "
      f"[{time.time() - t0:.0f}s]")

# ---- font --------------------------------------------------------------------------------------------------------------------
FONT_PREFIX = {"Arial": ("Arial", "arial"), "Helvetica": ("Helvetica",), "Liberation Sans": ("LiberationSans-",),
               "Arimo": ("Arimo",)}
FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
             os.path.expanduser("~/.local/share/fonts")]


def pick_font():
    """Arial, Helvetica, Liberation Sans, Arimo - the first one installed; if matplotlib's font cache misses a
    family, its files are looked up in the system font folders and registered."""
    for fam_ in ("Arial", "Helvetica", "Liberation Sans", "Arimo"):
        try:
            return fam_, font_manager.findfont(font_manager.FontProperties(family=fam_), fallback_to_default=False)
        except ValueError:
            pass
        files = sorted({p for d in FONT_DIRS for p in glob.glob(os.path.join(d, "**", "*"), recursive=True)
                        if os.path.basename(p).startswith(FONT_PREFIX[fam_]) and p.lower().endswith((".ttf", ".otf", ".ttc"))})
        for p in files:
            font_manager.fontManager.addfont(p)
        if files:
            print(f"  {fam_}: not in matplotlib's font cache; registered {len(files)} file(s) from the system font folders")
            try:
                return fam_, font_manager.findfont(font_manager.FontProperties(family=fam_), fallback_to_default=False)
            except ValueError:
                continue
    sys.exit("ABORT: none of Arial, Helvetica, Liberation Sans, Arimo is installed - no silent fallback.")


FONT, FONT_PATH = pick_font()
print(f"\n  font: {FONT} ({FONT_PATH})")
plt.rcParams.update({"font.family": FONT, "font.size": FS_MAIN, "text.color": C_TEXT, "pdf.fonttype": 42,
                     "ps.fonttype": 42, "figure.facecolor": "white", "savefig.facecolor": "white"})

# ---- the texts ------------------------------------------------------------------------------
order = g.q.sort_values(ascending=False).index.tolist()
FAM_HEAD, FAM_SUB = f"{N_FAM} FAMILIES", "circle marks the color used in the landscape"
CL_HEAD, CL_SUB = f"THE {N_TOP} LARGEST OF {N_CLUST} CLUSTERS", "square marks the family it belongs to"
fam_rows = [(f, f"{g.q[f]:,}  ({100 * g.q[f] / CLUSTERED:.1f}%)  ·  {g.c[f]} cluster{'s' if g.c[f] != 1 else ''}") for f in order]
cl_rows = [(f"{i + 1}. {r['name']}", r["family"],
            f"{int(r['n_questions']):,}  ({100 * r['n_questions'] / CLUSTERED:.1f}% of clustered, "
            f"{100 * r['n_questions'] / CORPUS_Q:.2f}% of corpus)") for i, r in top.iterrows()]

# ---- layout (mm): the map top left; the families in one column right of it, centred on its height, names broken at a
#      word boundary where they do not fit; below the map the ten largest clusters over the full width, three columns ----
fig = plt.figure(figsize=(W_MM * MM, 100 * MM))
_r = fig.canvas.get_renderer()


def w_mm(s, size, bold=False, italic=False):
    t = fig.text(0, 0, s, fontsize=size, fontweight="bold" if bold else "normal", style="italic" if italic else "normal")
    w = t.get_window_extent(_r).width / fig.dpi / MM
    t.remove()
    return w


def split3(rows):
    """three columns read downwards; the first columns take the remainder (10 -> 4/3/3)"""
    n, r = divmod(len(rows), 3)
    sizes = [n + (1 if k < r else 0) for k in range(3)]
    starts = [sum(sizes[:k]) for k in range(3)]
    return [rows[a:a + b] for a, b in zip(starts, sizes)]


MARK = 3.4                                  # mm from a column's left edge to its text (the circle or square before it)
EDGE, GAP_COL, GAP_MAP = 1.0, 4.0, 3.0
ROW_AIR, HEAD_AIR = 1.6, 2.0
MARGIN = 0.01                               # the map's data fill its box but for 1 % on each side
ASPECT = 6.80 / 6.08                        # the map box proportions
LINE_MAIN, LINE_SMALL = FS_MAIN * 1.2 * 25.4 / 72, FS_SMALL * 1.2 * 25.4 / 72      # mm
ROW = LINE_MAIN + LINE_SMALL + ROW_AIR                                              # one entry: name, numbers, air
HEAD = LINE_MAIN + LINE_SMALL + HEAD_AIR                                            # heading, italic line, air


def col_w(cols, head, sub, rows_w):
    w = [MARK + max(rows_w(r) for r in col) for col in cols]
    w[0] = max(w[0], w_mm(head, FS_MAIN, True), w_mm(sub, FS_SMALL, italic=True))
    return w


GAP_FAM, EDGE_R = 2.0, 1.0                                    # mm: the map's box to the family column; margin on the right
PITCH = (W_MM - 2 * EDGE - 2 * BOX_PAD + GAP_COL) / 3        # inside the grey box
X_COL = [EDGE + BOX_PAD + k * PITCH for k in range(3)]        # the cluster columns
fam_cols, cl_cols = [fam_rows], split3(cl_rows)
CL_H = HEAD + max(map(len, cl_cols)) * ROW - ROW_AIR


def wrap(name, width):
    """greedy at word boundaries; None if a word is wider than the column or more than two lines are needed"""
    lines, cur = [], ""
    for wd in name.split(" "):
        t = wd if not cur else cur + " " + wd
        if w_mm(t, FS_MAIN) <= width:
            cur = t
            continue
        if not cur or w_mm(wd, FS_MAIN) > width:
            return None
        lines.append(cur)
        cur = wd
    lines.append(cur)
    return lines if len(lines) <= 2 else None


def fam_fit(map_w):
    """the family column beside a map of this width: (broken names, column height) or None"""
    col = W_MM - EDGE - map_w - GAP_FAM - EDGE_R
    if max(w_mm(FAM_HEAD, FS_MAIN, True), w_mm(FAM_SUB, FS_SMALL, italic=True)) > col:
        return None                                           # heading and italic line unbroken
    if MARK + max(w_mm(s_, FS_SMALL) for _, s_ in fam_rows) > col:
        return None                                           # number lines on one line
    wr = {f_: wrap(f_, col - MARK) for f_, _ in fam_rows}
    if any(v is None for v in wr.values()):
        return None
    h = HEAD + sum(len(wr[f_]) * LINE_MAIN + LINE_SMALL for f_, _ in fam_rows) + (len(fam_rows) - 1) * ROW_AIR
    return wr, h


col_min = max(w_mm(FAM_HEAD, FS_MAIN, True), w_mm(FAM_SUB, FS_SMALL, italic=True),
              MARK + max(w_mm(s_, FS_SMALL) for _, s_ in fam_rows))
w_top = np.floor(10 * (W_MM - EDGE - GAP_FAM - EDGE_R - col_min)) / 10
cands = [round(w_top - 0.1 * i, 1) for i in range(int(10 * (w_top - 40)))]
for MAP_W in cands:
    MAP_H = MAP_W / ASPECT
    fit = fam_fit(MAP_W)
    if fit and fit[1] <= MAP_H and EDGE + MAP_H + GAP_MAP + CL_H + 2 * BOX_PAD + EDGE <= H_MAX:
        break
else:
    sys.exit(f"ABORT: no map width fits the family column beside it within {H_MAX:.0f} mm (tried {cands[0]}-{cands[-1]} mm)")
FAM_WRAP, FAM_H = fit
X_MAP, Y_MAP = EDGE, EDGE
X_FAM = EDGE + MAP_W + GAP_FAM
Y_FAM = Y_MAP + (MAP_H - FAM_H) / 2                           # centred on the map's height
Y_BOX = EDGE + MAP_H + GAP_MAP                                # top of the grey box
BOX_H = CL_H + 2 * BOX_PAD
Y_CL = Y_BOX + BOX_PAD                                        # top of the cluster block, inside the box
H_FIG = Y_BOX + BOX_H + EDGE
fig.set_size_inches(W_MM * MM, H_FIG * MM)
CL_W = col_w(cl_cols, CL_HEAD, CL_SUB, lambda r: max(w_mm(r[0], FS_MAIN), w_mm(r[2], FS_SMALL)))
_col = W_MM - EDGE - MAP_W - GAP_FAM - EDGE_R
print(f"\n  layout: 180 x {H_FIG:.1f} mm (at most {H_MAX:.0f}); map {MAP_W:.1f} x {MAP_H:.1f} mm at x {X_MAP:.1f}, y {Y_MAP:.1f} "
      f"(the widest that fits; searched down from {w_top:.1f} mm); air between entries {ROW_AIR} mm")
print(f"    family column at x {X_FAM:.1f} mm, {_col:.1f} mm wide (names {_col - MARK:.1f} mm), {FAM_H:.1f} mm high beside a map "
      f"{MAP_H:.1f} mm high: {Y_FAM - Y_MAP:.1f} mm above and below")
print(f"    names broken at a word boundary: " + "; ".join(" / ".join(v) for v in FAM_WRAP.values() if len(v) > 1))
print(f"    cluster columns at {', '.join(f'{x:.1f}' for x in X_COL)} mm; widest entry {', '.join(f'{w:.1f}' for w in CL_W)} mm "
      f"(rows {'/'.join(str(len(c)) for c in cl_cols)})")
print(f"    grey box {C_BOX}: x {EDGE:.1f}-{W_MM - EDGE:.1f} mm, y {Y_BOX:.1f}-{Y_BOX + BOX_H:.1f} mm ({W_MM - 2 * EDGE:.1f} x {BOX_H:.1f} mm), "
      f"padding {BOX_PAD} mm, no outline")

# ---- the map --------------------------------------------------------------------------------------------------------------------------------
ax = fig.add_axes([X_MAP / W_MM, 1 - (Y_MAP + MAP_H) / H_FIG, MAP_W / W_MM, MAP_H / H_FIG])
ax.axis("off")
ax.margins(MARGIN)
# the same ink per area of data as the reference render (0.6 pt^2; its data spanned the box less matplotlib's 5 % margins)
S_PT2 = REF_S * (MAP_W * MAP_H * MM * MM / (1 + 2 * MARGIN) ** 2) / (REF_MAP_IN2 / 1.1 ** 2)
for f in order:
    m = fams == f
    if m.any():
        ax.scatter(pts[m, 0], pts[m, 1], s=S_PT2, c=PAL[f], alpha=ALPHA, edgecolor="none", rasterized=True)
print(f"    point size {S_PT2:.3f} pt^2")


# ---- the two legends (positions in mm from the top) --------------------------------------------------------------------------------------
def T(x_mm, y_top_mm, s, size, **kw):
    """one text; kw gid = 'block|key' groups the lines of one broken name and marks its block"""
    return fig.text(x_mm / W_MM, 1 - y_top_mm / H_FIG, s, fontsize=size, va="center", **kw)


def mark(x_mm, y_top_mm, col, square):
    fig.add_artist(plt.Line2D([x_mm / W_MM], [1 - y_top_mm / H_FIG], marker="s" if square else "o", ls="",
                              ms=FS_MAIN * (0.86 if square else 0.95), color=col, markeredgewidth=0,
                              transform=fig.transFigure))


texts_small = []
y = Y_FAM + LINE_MAIN / 2
T(X_FAM, y, FAM_HEAD, FS_MAIN, fontweight="bold", color=C_TEXT, gid="fam|head")
texts_small.append(T(X_FAM, y + LINE_MAIN / 2 + LINE_SMALL / 2, FAM_SUB, FS_SMALL, style="italic", color=C_MUTED, gid="fam|sub"))
y_row = Y_FAM + HEAD
for i, (f, s) in enumerate(fam_rows):
    y = y_row + LINE_MAIN / 2
    mark(X_FAM + 1.3, y, PAL[f], square=False)
    for j, line in enumerate(FAM_WRAP[f]):                     # the second line flush under the first
        T(X_FAM + MARK, y + j * LINE_MAIN, line, FS_MAIN, color=C_TEXT, gid=f"fam|name{i}")
    y_num = y + (len(FAM_WRAP[f]) - 1) * LINE_MAIN + LINE_MAIN / 2 + LINE_SMALL / 2
    texts_small.append(T(X_FAM + MARK, y_num, s, FS_SMALL, color=C_MUTED, gid=f"fam|num{i}"))
    y_row += len(FAM_WRAP[f]) * LINE_MAIN + LINE_SMALL + ROW_AIR
box = Rectangle((EDGE / W_MM, 1 - (Y_BOX + BOX_H) / H_FIG), (W_MM - 2 * EDGE) / W_MM, BOX_H / H_FIG,
                transform=fig.transFigure, facecolor=C_BOX, edgecolor="none", zorder=1)
fig.add_artist(box)                                           # under the markers (2) and the texts (3)
y = Y_CL + LINE_MAIN / 2
T(X_COL[0], y, CL_HEAD, FS_MAIN, fontweight="bold", color=C_TEXT, gid="cl|head")
texts_small.append(T(X_COL[0], y + LINE_MAIN / 2 + LINE_SMALL / 2, CL_SUB, FS_SMALL, style="italic", color=C_MUTED, gid="cl|sub"))
for k, col in enumerate(cl_cols):
    for i, (n, f, s) in enumerate(col):
        y = Y_CL + HEAD + i * ROW + LINE_MAIN / 2
        mark(X_COL[k] + 1.2, y, PAL[f], square=True)
        T(X_COL[k] + MARK, y, n, FS_MAIN, color=C_TEXT, gid=f"cl|name{k}{i}")
        texts_small.append(T(X_COL[k] + MARK, y + LINE_MAIN / 2 + LINE_SMALL / 2, s, FS_SMALL, color=C_MUTED, gid=f"cl|num{k}{i}"))

# ---- checks on the drawn figure ------------------------------------------------------------------------------------------------------------
fig.canvas.draw()
_r = fig.canvas.get_renderer()
print("\n  checks")
texts = [t for t in fig.findobj(matplotlib.text.Text) if t.get_visible() and t.get_text().strip()]
bbs = [t.get_window_extent(_r) for t in texts]
fb = fig.bbox
check("every text inside the figure", all(fb.x0 <= b.x0 and b.x1 <= fb.x1 and fb.y0 <= b.y0 and b.y1 <= fb.y1 for b in bbs))
ov = [(texts[i].get_text(), texts[j].get_text()) for i in range(len(bbs)) for j in range(i + 1, len(bbs)) if bbs[i].overlaps(bbs[j])]
check("no two texts overlap", not ov, f"{ov[:3]}" if ov else "")
axb = ax.get_window_extent(_r)
check("no text over the map", not any(b.overlaps(axb) for b in bbs))
check(f"the figure at most {H_MAX:.0f} mm high", H_FIG <= H_MAX + 1e-9, f"{H_FIG:.1f} mm")
px_mm = MM * fig.dpi
_fam_b = [b for t, b in zip(texts, bbs) if str(t.get_gid()).startswith("fam|")]
_cl = [(t, b) for t, b in zip(texts, bbs) if str(t.get_gid()).startswith("cl|")]
check("every text belongs to the family column or the cluster block", len(_fam_b) + len(_cl) == len(texts))
check("the family column right of the map, at least 1.5 mm from its box", all(b.x0 >= axb.x1 + 1.5 * px_mm for b in _fam_b))
_top, _bot = (axb.y1 - max(b.y1 for b in _fam_b)) / px_mm, (min(b.y0 for b in _fam_b) - axb.y0) / px_mm
check("the family column within the map's height", _top >= 0 and _bot >= 0, f"ink {_top:.1f} mm below the map's top, {_bot:.1f} mm above its bottom")
check("the cluster block below the map and the family column", max(b.y1 for _, b in _cl) < min(axb.y0, min(b.y0 for b in _fam_b)))
crowd = []
for k in range(2):
    x_next = fb.x0 + X_COL[k + 1] / W_MM * fb.width
    right = max(b.x1 for t, b in _cl if X_COL[k] / W_MM - 1e-6 <= t.get_position()[0] < X_COL[k + 1] / W_MM - 1e-6)
    if right > x_next - 2.0 * px_mm:
        crowd.append(k + 1)
check("each cluster column ends at least 2 mm before the next one starts", not crowd, f"{crowd}" if crowd else "")
_right = (fb.x1 - max(b.x1 for b in bbs)) / px_mm
check("at least 1 mm margin on the right", _right >= 1.0, f"{_right:.1f} mm")
bxb = box.get_window_extent(_r)
_in = min(min(b.x0 - bxb.x0, bxb.x1 - b.x1, b.y0 - bxb.y0, bxb.y1 - b.y1) for _, b in _cl) / px_mm
check("the cluster texts inside the grey box, at least 1.5 mm from its edges", _in >= 1.5, f"{_in:.1f} mm")
check("the grey box below the map and the family column, 1 mm from the figure's edges",
      bxb.y1 < min(axb.y0, min(b.y0 for b in _fam_b)) and abs((fb.x1 - bxb.x1) / px_mm - EDGE) < 0.05
      and abs((bxb.x0 - fb.x0) / px_mm - EDGE) < 0.05 and abs((bxb.y0 - fb.y0) / px_mm - EDGE) < 0.05)
sizes = {round(t.get_fontsize(), 2) for t in texts}
small_ok = all(round(t.get_fontsize(), 2) == FS_SMALL for t in texts_small)
check("type: 7 pt and 6 pt only, the number and italic lines at 6 pt, nothing smaller", sizes <= {FS_MAIN, FS_SMALL} and small_ok,
      f"{sorted(sizes)}")
# one text per entry: the lines of a broken name (same gid) are joined, top line first
_groups, _order = {}, []
for t in texts:
    key = t.get_gid() if str(t.get_gid()).startswith("fam|name") else id(t)
    if key not in _groups:
        _groups[key] = []
        _order.append(key)
    _groups[key].append(t)
shown = ["\n".join(t.get_text() for t in sorted(_groups[k], key=lambda t: -t.get_position()[1])) for k in _order]
broken = [s_ for s_ in shown if "\n" in s_]
check("names broken only at a word boundary into two lines, nothing else broken",
      all(s_.count("\n") == 1 and s_.replace("\n", " ") in set(fam.family) for s_ in broken), f"{len(broken)} broken")
stop()

# ---- write: PNG and PDF ---------------------------------------------------------------------------------------------------
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
PDF = os.path.splitext(OUT)[0] + ".pdf"
fig.savefig(OUT, dpi=DPI, facecolor="white")
fig.savefig(PDF, dpi=DPI, facecolor="white", metadata={"CreationDate": None})   # the map embedded as a 600-dpi raster
print(f"\n  wrote {OUT} and {PDF} (180 x {H_FIG:.1f} mm, map {MAP_W:.1f} x {MAP_H:.1f} mm)")
