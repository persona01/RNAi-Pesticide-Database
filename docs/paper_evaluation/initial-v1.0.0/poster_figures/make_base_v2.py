# -*- coding: utf-8 -*-
"""Base version of the poster figures, rebuilt against the defect list.

Defects addressed
 1 vector output (PDF/SVG)          -> matplotlib, no raster compositing
 2 typography (Arial, 3 sizes)      -> single family, tabular numerals, 3-level scale
 3 palette (muted, no semantic clash)-> desaturated 5-colour set + neutral guides
 4 alignment                        -> numeric columns right-aligned to shared rules
 5 mark grammar                     -> hairline strokes, capped whiskers, soft weak-row
 7 no sentences inside canvas       -> labels and values only
 8 English only                     -> no CJK in the canvas

Canvas: 237 x 170 mm.  Data: frozen snapshot v1.0.0 (2026-07-16) + reader suite (10 papers).
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch
from matplotlib.lines import Line2D

MM = 1 / 25.4
W, H = 237 * MM, 170 * MM

INK = "#1F2328"
MID = "#5B6169"
FAINT = "#8A9096"
RULE = "#D8DBDF"
GRID = "#C9CDD2"
REF = "#9AA0A6"

C = {
    "Others": "#8A8F96",
    "SIGS": "#4E7A5E",
    "MIGS": "#B46A3C",
    "HIGS": "#4A6E9B",
    "VIGS": "#7A5C8A",
}
DATA = "#3C5A78"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica"],
    "font.size": 8.5,
    "axes.linewidth": 0.6,
    "pdf.fonttype": 42,
    "svg.fonttype": "none",
})

fig = plt.figure(figsize=(W, H))

# ---- canvas in millimetres -------------------------------------------------
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 237)
ax.set_ylim(170, 0)
ax.axis("off")


def txt(x, y, s, size=8.5, color=INK, weight="normal", ha="left", va="baseline"):
    return ax.text(x, y, s, fontsize=size, color=color, fontweight=weight,
                   ha=ha, va=va, zorder=5)


# ============================================================ panel A
txt(10, 7.5, "A", 11, INK, "bold")
txt(17, 7.5, "Database composition", 11, INK, "bold")

RECORDS = [("Others", 4974), ("SIGS", 1648), ("MIGS", 369), ("HIGS", 359), ("VIGS", 127)]
TOTAL = sum(n for _, n in RECORDS)

cells = []
for name, n in RECORDS:
    cells.extend([name] * int(round(n / 100.0)))

COLS, CELL, GAP = 15, 4.4, 0.75
GX, GY = 10, 15
for i, name in enumerate(cells[:75]):
    r, c = divmod(i, COLS)
    ax.add_patch(Rectangle((GX + c * (CELL + GAP), GY + r * (CELL + GAP)),
                           CELL, CELL, facecolor=C[name], edgecolor="none", zorder=3))

txt(10, 43.5, "1 square = 100 records", 8, MID)

# total
txt(95, 20.5, "{:,}".format(TOTAL), 17, INK, "normal")
txt(95, 25.0, "records", 8, MID)
txt(95, 30.0, "267 pests", 8, MID)
txt(95, 34.0, "4,729 genes", 8, MID)
txt(95, 38.0, "2,357 refs", 8, MID)
txt(95, 42.0, "2,313 DOI", 8, MID)

# legend with right-aligned numeric columns
LX, LY = 124, 15
NAME_X, N_X, PCT_X = LX + 4.6, LX + 52, LX + 74
txt(NAME_X, LY - 1.0, "strategy", 8, MID)
txt(N_X, LY - 1.0, "n", 8, MID, ha="right")
txt(PCT_X, LY - 1.0, "%", 8, MID, ha="right")
for i, (name, n) in enumerate(RECORDS):
    y = LY + 3.4 + i * 5.2
    ax.add_patch(Rectangle((LX, y - 2.4), 2.9, 2.9, facecolor=C[name], edgecolor="none"))
    txt(NAME_X, y, name, 8.5, INK)
    txt(N_X, y, "{:,}".format(n), 8.5, MID, ha="right")
    txt(PCT_X, y, "{:.1f}".format(100.0 * n / TOTAL), 8.5, MID, ha="right")

# ============================================================ panel B
txt(10, 55.5, "B", 11, INK, "bold")
txt(17, 55.5, "Per-column recall, 95% CI", 11, INK, "bold")

ROWS = [
    ("Target pest", 16, 100.0, 80.6, 100.0),
    ("RNA type", 10, 100.0, 72.2, 100.0),
    ("Feeding material", 11, 100.0, 74.1, 100.0),
    ("Target gene", 46, 95.7, 85.5, 98.8),
    ("Delivery material", 16, 93.8, 71.7, 98.9),
    ("Dosage", 30, 93.3, 78.7, 98.2),
    ("RNA length", 14, 92.9, 68.5, 98.7),
    ("Rel. mRNA level", 48, 87.5, 75.3, 94.1),
    ("Duration", 16, 87.5, 64.0, 96.5),
    ("Phenotypic result", 52, 86.5, 74.7, 93.3),
    ("Gene function", 21, 81.0, 60.0, 92.3),
    ("Application method", 4, 75.0, 30.1, 95.4),
]

PX0, PX1 = 96, 182          # plot span in mm
ROWY0, RH = 63.0, 7.0

ax_b = fig.add_axes([PX0 / 237, (170 - (ROWY0 + RH * len(ROWS))) / 170,
                     (PX1 - PX0) / 237, (RH * len(ROWS)) / 170])
ax_b.set_xlim(0, 100)
ax_b.set_ylim(len(ROWS), 0)
ax_b.set_facecolor("none")
for s in ("top", "right", "left"):
    ax_b.spines[s].set_visible(False)
ax_b.spines["bottom"].set_color(GRID)
ax_b.spines["bottom"].set_linewidth(0.6)
ax_b.set_yticks([])
ax_b.set_xticks([0, 25, 50, 75, 100])
ax_b.tick_params(axis="x", colors=MID, labelsize=8, length=2.5, width=0.6, pad=2)
ax_b.tick_params(axis="y", length=0)
ax_b.grid(False)

# series name
txt(92, 61.2, "GPT-5.6", 8, MID, ha="right")

# reference line
ax_b.axvline(90.7, color=REF, lw=0.7, ls=(0, (4, 2.5)), zorder=1)
ax_b.text(90.7, -0.55, "90.7", fontsize=7.5, color=MID, ha="center", va="bottom")

for i, (name, n, p, lo, hi) in enumerate(ROWS):
    weak = n < 10
    edge = "#B0B4B8" if weak else DATA
    face = "#B0B4B8" if weak else DATA
    lab = FAINT if weak else INK
    ax_b.plot([lo, hi], [i + 0.5, i + 0.5], color=edge, lw=1.1, solid_capstyle="butt", zorder=3)
    for xx in (lo, hi):
        ax_b.plot([xx, xx], [i + 0.5 - 0.16, i + 0.5 + 0.16], color=edge, lw=1.1, zorder=3)
    ax_b.plot([p], [i + 0.5], marker="o", ms=3.1, color=face, mec="none", zorder=4)
    txt(93, ROWY0 + RH * i + RH / 2 + 0.6, name, 8.5, lab, ha="right")
    txt(196, ROWY0 + RH * i + RH / 2 + 0.6, "{:.1f}".format(p), 8.5, lab, ha="right")
    txt(214, ROWY0 + RH * i + RH / 2 + 0.6, "{:,}".format(n), 8.5, FAINT, ha="right")

# column headers
txt(196, 61.2, "%", 8, MID, ha="right")
txt(214, 61.2, "n", 8, MID, ha="right")
txt((PX0 + PX1) / 2, ROWY0 + RH * len(ROWS) + 6.0, "Recall (%)", 8, MID, ha="center")

# ---- export ---------------------------------------------------------------
import os
out = os.path.dirname(os.path.abspath(__file__))
for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {})):
    fig.savefig(os.path.join(out, "base_v2." + ext), facecolor="white",
                bbox_inches=None, **kw)
print("saved base_v2.png / .pdf / .svg")
