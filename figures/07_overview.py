#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
The study at a glance: HEARD and ANCHOR as two framed rows of four steps each, the link between
them by patient and calendar year at the right, and a preview of the results by CKM stage below.
HEARD: messages chained into episodes, an example message, its five-field need record, and the
map of the clustered needs. ANCHOR: the structured record, the guideline applied as rules, the
five stages, and one patient's stage in every calendar year. The link card lists needs by year
with the stage of that year. The results row shows the five maps of the need profile per stage,
the mean clustered needs per patient-year at each stage as a line, and the share of the core CKM
themes among the clustered needs at each stage as bars from 0 to 100 percent.
The example message, its record and the example patient with their years, stages and needs are
constructed for the drawing. The counts in the captions are those the study reports.
The map of the clustered needs is cut from the render of 02_landscape.py, the five stage maps
from the render of 03_stage_profiles.py by that script's geometry. Clustered needs per
patient-year are the needs counted at the stage of their episode (the stage totals of --themes)
over the patient-years of the stage (py_all of --volume). The core share is the share of the
themes of relevance "core" in --themes, drawn and printed rounded half up to one decimal.
The figure is 180 x 109 mm; type is 7 pt, headings 8 pt and small print 6 pt, in Arial,
Helvetica, Liberation Sans or Arimo, whichever is installed first.
Inputs:
  --landscape       the PNG written by 02_landscape.py
  --stage-profiles  the PNG written by 03_stage_profiles.py
  --themes          the table written by analysis/20_logistics_and_movers.py (its --out)
  --volume          the table written by analysis/06_volume_by_stage.py (its --out)
Output:
  --out             PNG at 600 dpi; a PDF with the same name beside it, the fonts embedded
"""
import argparse
import glob
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
from PIL import Image

parser = argparse.ArgumentParser(description="The study at a glance.")
parser.add_argument("--landscape", required=True, help="PNG written by 02_landscape.py")
parser.add_argument("--stage-profiles", required=True,
                    help="PNG written by 03_stage_profiles.py")
parser.add_argument("--themes", required=True,
                    help="table written by analysis/20_logistics_and_movers.py")
parser.add_argument("--volume", required=True,
                    help="table written by analysis/06_volume_by_stage.py")
parser.add_argument("--out", required=True, help="output PNG; the PDF is written beside it")
args = parser.parse_args()

Image.MAX_IMAGE_PIXELS = None
C_TEXT, C_MUTED, C_LINE, C_CARD, C_CKM = "#1A1A1A", "#5A6470", "#C8CDD3", "#F3F4F6", "#9E3D2E"
C_HEARD, C_ANCHOR = "#2E6E8E", "#5E1A20"                      # the two frames
T_HEARD, T_ANCHOR = "#EAF1F5", "#F6ECEB"                      # their tints
FS, FS_H, FS_S = 7.0, 8.0, 6.0
MM = 1 / 25.4
W, H = 180.0, 109.0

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
plt.rcParams.update({"font.family": FONT, "font.size": FS, "text.color": C_TEXT, "pdf.fonttype": 42, "savefig.bbox": None,
                     "figure.facecolor": "white", "savefig.facecolor": "white", "axes.linewidth": 0.5})

NCOL = [f"n_Stage_{s}" for s in range(5)]
TH = pd.read_csv(args.themes)
NEEDS = TH[NCOL].sum().to_numpy(dtype=float)                  # clustered needs per stage
PY = pd.read_csv(args.volume).set_index("stage").py_all.reindex(
    [f"Stage_{s}" for s in range(5)]).to_numpy(dtype=float)   # patient-years per stage
PER_PY = [n / p for n, p in zip(NEEDS, PY)]
CORE = [float(Decimal(repr(round(float(v), 6))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
        for v in 100 * TH[TH.relevance == "core"][NCOL].sum().to_numpy(dtype=float) / NEEDS]
STAGE_TXT = ["No risk factors", "Excess or dysfunctional adiposity", "Metabolic risk factors or CKD", "Subclinical CVD", "Clinical CVD"]
HEARD_SUB = "patient needs, extracted from portal messages"
ANCHOR_SUB = "a CKM stage for every patient in every calendar year, from the structured record"
HEARD_LINE = ("An on-premise language model extracts each need",
              "a patient raised and writes it as a five-field record")
RAMP = ["#E9D5D0", "#DDB7AE", "#CC9285", "#B6665A", C_CKM]

fig = plt.figure(figsize=(W * MM, H * MM))
bg = fig.add_axes([0, 0, 1, 1])
bg.axis("off")
bg.set_xlim(0, W)
bg.set_ylim(H, 0)


def rbox(x, y, w, h, fc, ec="none", lw=0.5, r=1.4, ls="-"):
    bg.add_patch(FancyBboxPatch((x + r, y + r), w - 2 * r, h - 2 * r, boxstyle=f"round,pad={r},rounding_size={r}", facecolor=fc, edgecolor=ec, lw=lw, linestyle=ls))


def arrow(x0, y0, x1, y1, color=C_MUTED):
    bg.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=6, lw=0.7, color=color, shrinkA=0, shrinkB=0))


def t(x, y, s, **k):
    k.setdefault("ha", "left")
    k.setdefault("va", "center")
    bg.text(x, y, s, **k)


def inset(x, y, w, h):
    return fig.add_axes([x / W, 1 - (y + h) / H, w / W, h / H])


def stage_chip(x, y, s, w=3.6, h=3.4, fs=FS, r=0.7):
    rbox(x, y, w, h, RAMP[s], r=r)
    t(x + w / 2, y + h / 2 + 0.05, str(s), ha="center", fontweight="bold", color="white" if s >= 3 else C_TEXT, fontsize=fs)


FW = 135.0                                                     # width of the two method frames
X1, X2, X3, X4 = 3.0, 32.5, 64.5, 103.5                        # the four steps start at the same x in both frames
ARROWS = ((28.8, 31.6), (61.2, 63.8), (100.8, 103.0))           # and the three arrows sit at the same x
CARD_Y, CARD_H, MID, CAP1, CAP2 = 7.6, 14.6, 14.9, 25.8, 29.0  # offsets inside a frame: card top and height, arrow level, two caption rows
HH = 33.0
# ---------------------------------------------------------------- HEARD
HY = 0.5
rbox(0.4, HY, FW, HH, T_HEARD, ec=C_HEARD, lw=0.8, ls=(0, (4, 2.5)))
t(3.0, HY + 4.0, "HEARD", color=C_HEARD, fontsize=FS_H, fontweight="bold")
t(16.0, HY + 4.05, HEARD_SUB, color=C_MUTED)
for a0, a1 in ARROWS:
    arrow(a0, HY + MID, a1, HY + MID)
# step 1: messages and episodes
for k, (bx, bw, fc) in enumerate(((X1, 17, "white"), (X1 + 8, 17, "#D5E2EA"), (X1, 14, "white"))):
    yy = HY + CARD_Y + 0.3 + k * 4.9
    rbox(bx, yy, bw, 4.0, fc, ec=C_LINE if fc == "white" else "none", r=1.0)
    for j in range(2):
        bg.plot([bx + 1.8, bx + bw - (2.6 if j == 0 else 6.0)], [yy + 1.35 + j * 1.3] * 2, color=C_LINE if fc == "white" else "#A9BFCC", lw=0.8, solid_capstyle="round")
t(X1, HY + CAP1, "55 million messages,", fontweight="bold")
t(X1, HY + CAP2, "chained into episodes")
# step 2: an example message
rbox(X2, HY + CARD_Y, 28.0, CARD_H, "white", ec=C_LINE, r=1.2)
t(X2 + 2.0, HY + MID, "“Could I get a refill\nof my blood pressure\npills before my trip?”", linespacing=1.25)
# step 3: its five-field record
rbox(X3, HY + CARD_Y, 34.5, CARD_H, "white", ec=C_HEARD, lw=0.6, r=1.2)
REC = (("Need", "Medication refill"), ("Specifics", "blood pressure pills"), ("Type", "request"), ("Answer", "sent to pharmacy"), ("Status", "answered"))
for k, (a, b) in enumerate(REC):
    yy = HY + CARD_Y + 2.1 + k * 2.6
    t(X3 + 2.0, yy, a, color=C_HEARD, fontsize=FS_S)
    t(X3 + 13.0, yy, b, fontsize=FS_S)
t(X2, HY + CAP1, HEARD_LINE[0])
t(X2, HY + CAP2, HEARD_LINE[1])
# step 4: clustered into themes (the map area of the landscape render)
r1 = Image.open(args.landscape).convert("RGB")
r1 = r1.crop((0, 60, int(0.752 * r1.size[0]), int(0.748 * r1.size[1])))
mw = 16.6
mh = mw * r1.size[1] / r1.size[0]
ax = inset(X4, HY + CARD_Y + (CARD_H - mh) / 2, mw, mh)
thumb = np.asarray(r1.resize((1100, int(1100 * r1.size[1] / r1.size[0])), Image.LANCZOS)).astype(float)
ax.imshow((thumb * np.array(matplotlib.colors.to_rgb(T_HEARD))).astype(np.uint8), interpolation="lanczos")
ax.axis("off")
t(X4 + mw + 1.4, HY + MID - 1.5, "115 clusters,", fontsize=FS_S)
t(X4 + mw + 1.4, HY + MID + 1.5, "13 families", fontsize=FS_S)
t(X4, HY + CAP1, "19.6 million needs,", fontweight="bold")
t(X4, HY + CAP2, "clustered into themes")

# ---------------------------------------------------------------- ANCHOR
AY = HY + HH + 2.5
rbox(0.4, AY, FW, HH, T_ANCHOR, ec=C_ANCHOR, lw=0.8, ls=(0, (4, 2.5)))
t(3.0, AY + 4.0, "ANCHOR", color=C_ANCHOR, fontsize=FS_H, fontweight="bold")
t(18.6, AY + 4.05, ANCHOR_SUB, color=C_MUTED)
for a0, a1 in ARROWS:
    arrow(a0, AY + MID, a1, AY + MID)
# step 1: the structured record, a small table
rbox(X1, AY + CARD_Y, 25.0, CARD_H, "white", ec=C_LINE, r=1.0)
for k, lab in enumerate(("Diagnoses", "Laboratory values", "Medications", "Vital signs")):
    yy = AY + CARD_Y + 2.2 + k * 3.4
    t(X1 + 1.8, yy, lab, fontsize=FS_S)
    if k:
        bg.plot([X1 + 0.8, X1 + 24.2], [yy - 1.7] * 2, color=C_LINE, lw=0.4)
t(X1, AY + CAP1, "Structured record")
# step 2: the guideline, applied as rules: a card of rule rows (condition -> stage)
rbox(X2, AY + CARD_Y, 28.0, CARD_H, "white", ec=C_ANCHOR, lw=0.6, r=1.0)
t(X2 + 2.0, AY + CARD_Y + 2.2, "IF", color=C_ANCHOR, fontsize=FS_S, fontweight="bold")
t(X2 + 18.6, AY + CARD_Y + 2.2, "THEN", color=C_ANCHOR, fontsize=FS_S, fontweight="bold")
for k, (wd, sg) in enumerate(((12.0, 4), (9.5, 3), (13.0, 2))):
    yy = AY + CARD_Y + 5.6 + k * 3.4
    bg.plot([X2 + 2.2, X2 + 2.2 + wd], [yy, yy], color=C_LINE, lw=1.6, solid_capstyle="round")
    arrow(X2 + 16.2, yy, X2 + 18.2, yy)
    stage_chip(X2 + 18.6, yy - 1.35, sg, w=7.0, h=2.7, fs=FS_S, r=0.6)
t(X2, AY + CAP1, "2026 CKM guideline,")
t(X2, AY + CAP2, "applied as fixed rules")
# step 3: the five stages
for s in range(5):
    yy = AY + CARD_Y - 0.4 + s * 4.5
    stage_chip(X3, yy, s, w=3.4, h=3.2)
    t(X3 + 4.6, yy + 1.65, STAGE_TXT[s], fontsize=FS_S)
# step 4: the longitudinal record of one example patient, a stage for every calendar year
RUNS = ((0, 2009, 2011), (1, 2012, 2016), (2, 2017, 2022), (3, 2023, 2026))   # stage, first year, last year
STAGE_OF = {y: sg for sg, y0, y1 in RUNS for y in range(y0, y1 + 1)}
assert sorted(STAGE_OF) == list(range(2009, 2027))
CW_Y = 30.0 / 18                                               # one calendar year
for y in range(2009, 2027):
    bg.add_patch(Rectangle((X4 + (y - 2009) * CW_Y + 0.12, AY + MID - 2.3), CW_Y - 0.24, 4.6, facecolor=RAMP[STAGE_OF[y]], edgecolor="none"))
for sg, y0, y1 in RUNS:
    t(X4 + ((y0 + y1 + 1) / 2 - 2009) * CW_Y, AY + MID + 0.05, str(sg), ha="center", fontweight="bold", color="white" if sg >= 3 else C_TEXT)
t(X4, AY + MID - 4.6, "2009", fontsize=FS_S, color=C_MUTED)
t(X4 + 30.0, AY + MID - 4.6, "2026", fontsize=FS_S, color=C_MUTED, ha="right")
t(X4, AY + MID + 4.7, "one patient, staged every year", fontsize=FS_S, color=C_MUTED)
t(X4, AY + CAP1, "603,327 patients,", fontweight="bold")
t(X4, AY + CAP2, "2.0 million patient-years")

# ---------------------------------------------------------------- the link
LX, LW = 139.5, 40.1
MB = AY + HH                                                   # bottom of the method part
rbox(LX, HY, LW, MB - HY, C_CARD)
t(LX + LW / 2, HY + 4.0, "Linked by patient", fontsize=FS_H, fontweight="bold", ha="center")
t(LX + LW / 2, HY + 7.6, "and calendar year", fontsize=FS_H, fontweight="bold", ha="center")
arrow(FW + 0.6, HY + MID, LX + 0.2, HY + MID, C_HEARD)
arrow(FW + 0.6, AY + MID, LX + 0.2, AY + MID, C_ANCHOR)
# several needs per year; the first is the HEARD example's, and each year's stage is taken from
# the example patient's record above
GROUPS = ((2020, ("Medication refill", "Lab results", "Appointment request")),
          (2021, ("Statin side effects", "Home blood pressure")),
          (2023, ("Cardiology referral", "Stress test result")))
t(LX + 5.4, HY + 13.2, "year", color=C_MUTED, fontsize=FS_S, ha="center")
t(LX + 12.3, HY + 13.2, "stage", color=C_ANCHOR, fontsize=FS_S, ha="center")
t(LX + 26.9, HY + 13.2, "needs written that year", color=C_HEARD, fontsize=FS_S, ha="center")
PITCH, yy = 4.5, HY + 15.6
for g, (year, needs) in enumerate(GROUPS):
    h = len(needs) * PITCH
    if g:
        bg.plot([LX + 2.2, LX + LW - 2.2], [yy - 1.2, yy - 1.2], color=C_LINE, lw=0.4)
    t(LX + 5.4, yy + h / 2 - 0.3, str(year), ha="center", fontsize=FS_S, color=C_MUTED)
    stage_chip(LX + 9.7, yy + h / 2 - 2.6, STAGE_OF[year], w=5.2, h=4.6)
    for k, lab in enumerate(needs):
        rbox(LX + 16.4, yy + k * PITCH, 21.4, PITCH - 0.7, "white", ec=C_HEARD, lw=0.6, r=0.8)
        t(LX + 27.1, yy + k * PITCH + (PITCH - 0.7) / 2 + 0.05, lab, ha="center", fontsize=FS_S)
    yy += h + 2.4
for k, line in enumerate(("Each need is analyzed", "at the stage of the year", "it was written")):
    t(LX + LW / 2, HY + 56.4 + k * 3.2, line, color=C_MUTED, ha="center")

# ---------------------------------------------------------------- the result, in a frame of its own
RY = MB + 3.5
RH = H - 0.5 - RY
arrow(LX + LW / 2, MB + 0.2, LX + LW / 2, RY - 0.2)
rbox(0.4, RY, W - 0.8, RH, "white", ec=C_MUTED, lw=0.6)
t(3.0, RY + 4.0, "RESULTS", fontsize=FS_H, fontweight="bold")
RESULT_SUB = "each CKM stage has its own need profile, a distinct mix of the themes patients raise"
t(18.4, RY + 4.05, RESULT_SUB, color=C_MUTED)
st = Image.open(args.stage_profiles).convert("RGB")
pxmm = st.size[0] / 180.0
PW = (180.0 - 2 - 2 * 3) / 3
PH = PW / (6.80 / 6.08)
cell = {0: (0, 0), 1: (0, 1), 2: (0, 2), 3: (1, 0), 4: (1, 1)}
MWID = 24.2
MHEI = MWID * PH / PW
for s in range(5):
    r, c = cell[s]
    x0, y0 = 1 + c * (PW + 3), 1 + r * (4.2 + PH + 3) + 4.2
    im = st.crop((int(x0 * pxmm), int(y0 * pxmm), int((x0 + PW) * pxmm), int((y0 + PH) * pxmm)))
    xx = 2.6 + s * (MWID + 1.0)
    ax = inset(xx, RY + 11.6, MWID, MHEI)
    ax.imshow(np.asarray(im.resize((900, int(900 * im.size[1] / im.size[0])), Image.LANCZOS)), interpolation="lanczos")
    ax.axis("off")
    t(xx + MWID / 2, RY + 9.25, f"Stage {s}", fontweight="bold", ha="center")
bg.plot([129.6, 129.6], [RY + 7.0, RY + RH - 2.0], color=C_LINE, lw=0.5)
C_REST = "#C9CED4"                                             # all other needs


def chart(x, y, w, h, title, ticks):
    ax = inset(x, y, w, h)
    ax.set_xticks(range(5))
    ax.set_xticklabels([str(s) for s in range(5)])
    ax.set_yticks(ticks)
    ax.tick_params(axis="both", length=2, width=0.5, pad=1.5, labelsize=FS_S, color=C_MUTED, labelcolor=C_TEXT)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(C_MUTED)
    ax.set_ylim(0, ticks[-1])
    ax.set_xlim(-0.75, 4.6)
    ax.set_xlabel("CKM stage", fontsize=FS_S, labelpad=1.2)
    ax.patch.set_alpha(0)
    t(x - 4.4, y - 4.6, title, linespacing=1.2, va="center")
    return ax


ax = chart(136.6, RY + 13.6, 14.6, 16.4, "Mean needs per\npatient-year", [0, 5, 10])
ax.plot(range(5), PER_PY, color=C_CKM, lw=1.0, marker="o", ms=2.6, clip_on=False)
for s in (0, 4):
    ax.text(s + (0.25 if s == 0 else 0), PER_PY[s] + 0.55, f"{PER_PY[s]:.2f}", ha="center",
            va="bottom", fontsize=FS_S)
# the core CKM themes: one bar per stage from 0 to 100 %, the core share below, the rest above
ax = chart(160.2, RY + 13.6, 17.0, 16.4, "Core CKM themes,\nshare of needs (%)",
           [0, 25, 50, 75, 100])
ax.bar(range(5), [100.0] * 5, width=0.66, color=C_REST, edgecolor="none")
ax.bar(range(5), CORE, width=0.66, color=C_CKM, edgecolor="none")
for s in (0, 4):
    ax.text(s + (0.2 if s == 0 else -0.2), CORE[s] + 2.5, f"{CORE[s]:.1f}", ha="center",
            va="bottom", fontsize=FS_S)

fig.savefig(args.out, dpi=600)
fig.savefig(args.out.rsplit(".", 1)[0] + ".pdf", dpi=600)
print(f"  wrote {args.out} and the PDF beside it: {W:.1f} x {H:.1f} mm, font {FONT}")
print("  clustered needs per patient-year, stages 0 to 4: "
      + " / ".join(f"{v:.2f}" for v in PER_PY))
print("  core CKM share of the clustered needs, stages 0 to 4: "
      + " / ".join(f"{v:.1f}" for v in CORE))
