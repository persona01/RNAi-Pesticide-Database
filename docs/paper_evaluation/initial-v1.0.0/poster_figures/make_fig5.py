# -*- coding: utf-8 -*-
"""F5 (new): two narrow panels — paired dumbbell (no numeric columns) + paired outcome.

Canvas 237 x 125 mm.  Vector out.  No caption text in or around the canvas.
Data: initial-v1.0.0 assistant review, 50 paired cases.
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
INK, MID, FAINT, RULE = "#1F2328", "#5B6169", "#8A9096", "#D8DBDF"
GRID, REF = "#C9CDD2", "#9AA0A6"
DEEP, PALE = "#3C5A78", "#B0B4B8"
TIE, LOSS = "#A8AEB4", "#C9CDD2"

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica"],
    "font.size": 8.5, "axes.linewidth": 0.6,
    "pdf.fonttype": 42, "svg.fonttype": "none",
})

W, H = 237, 125
fig = plt.figure(figsize=(W / 25.4, H / 25.4))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(H, 0)
ax.axis("off")


def txt(x, y, s, size=8.5, color=INK, weight="normal", ha="left", va="baseline"):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, zorder=6)


txt(10, 8, "5", 11, FAINT, "bold")
txt(17, 8, "Assistant performance", 11, INK, "bold")
txt(10, 17.5, "a", 8.5, INK, "bold")
txt(15, 17.5, "Score by question type", 8.5, MID)
txt(132, 17.5, "b", 8.5, INK, "bold")
txt(137, 17.5, "Paired outcome", 8.5, MID)

# ---------------------------------------------------------------- panel a
ROWS = [
    ("Out of scope", 0.90, 0.35), ("Single entity", 0.72, 0.00), ("Concept", 0.70, 0.85),
    ("Aggregate", 0.60, 0.05), ("Simple multitask", 0.50, 0.40), ("Cross-table", 0.40, 0.00),
    ("Single field", 0.39, 0.00), ("Normalization", 0.25, 0.25),
]
PX0, PX1, TOP, RH = 76, 118, 27.0, 8.8

axb = fig.add_axes([PX0 / W, (H - (TOP + RH * len(ROWS))) / H, (PX1 - PX0) / W, (RH * len(ROWS)) / H])
axb.set_xlim(-0.04, 1.04)
axb.set_ylim(len(ROWS), 0)
axb.set_facecolor("none")
for s in ("top", "right", "left"):
    axb.spines[s].set_visible(False)
axb.spines["bottom"].set_color(GRID)
axb.spines["bottom"].set_linewidth(0.6)
axb.set_yticks([])
axb.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
axb.set_xticklabels(["0", "0.25", "0.50", "0.75", "1.00"])
axb.tick_params(axis="x", colors=MID, labelsize=8, length=2.5, width=0.6, pad=2)
axb.tick_params(axis="y", length=0)
axb.axvline(0.75, color=REF, lw=0.7, ls=(0, (4, 2.5)), zorder=1)

for i, (name, v, nt) in enumerate(ROWS):
    y = i + 0.5
    axb.plot([nt, v], [y, y], color=RULE, lw=1.2, zorder=2, solid_capstyle="round")
    axb.plot([nt], [y], marker="o", ms=3.8, color=PALE, mec="none", zorder=3, clip_on=False)
    axb.plot([v], [y], marker="o", ms=3.8, color=DEEP, mec="none", zorder=4, clip_on=False)
    txt(72, TOP + RH * i + RH / 2 + 0.6, name, 8.5, INK, ha="right")

ly = TOP + RH * len(ROWS) + 12
ax.add_patch(Rectangle((PX0 + 2, ly - 2.1), 2.9, 2.9, facecolor=DEEP, edgecolor="none"))
txt(PX0 + 6.4, ly, "with DB", 8, DEEP)
ax.add_patch(Rectangle((PX0 + 21, ly - 2.1), 2.9, 2.9, facecolor=PALE, edgecolor="none"))
txt(PX0 + 25.4, ly, "no tool", 8, MID)

# ---------------------------------------------------------------- panel b
BX = 132
BY = 28.0
txt(BX, BY - 3.0, "n = 50", 8, FAINT)

bars = [("Win", 31, DEEP), ("Tie", 10, TIE), ("Loss", 9, LOSS)]
for i, (name, n, col) in enumerate(bars):
    y = BY + i * 9.5
    txt(160, y + 3.0, name, 8.5, INK, ha="right")
    ax.add_patch(Rectangle((164, y), n * 1.0, 5.6, facecolor=col, edgecolor="none"))
    txt(164 + n * 1.0 + 2.0, y + 3.0, str(n), 8.5, MID)

ax.plot([BX, 227], [BY + 3 * 9.5 + 0.5] * 2, color=RULE, lw=0.6)

# 2x2 discordance table
TY = BY + 3 * 9.5 + 9.0
C1, C2 = 180, 204
txt((C1 + C2) / 2, TY - 6.0, "no tool", 8, MID, ha="center")
ax.plot([C1 - 9, C2 + 9], [TY - 4.2] * 2, color=RULE, lw=0.6)
txt(C1, TY, "fail", 8, MID, ha="center")
txt(C2, TY, "success", 8, MID, ha="center")

rows = [("success", TY + 6.5, 5, 18), ("fail", TY + 16.5, 1, 26)]
for label, y, left, right in rows:
    txt(166, y, label, 8, MID, ha="right", va="center")
    for x, v in ((C1, left), (C2, right)):
        ax.add_patch(Rectangle((x - 9, y - 5), 18, 9, facecolor="white",
                               edgecolor=RULE, linewidth=0.7))
        txt(x, y, str(v), 9, INK if v in (18, 1) else MID, ha="center", va="center")

txt((C1 + C2) / 2, TY + 27, "18 : 1    McNemar p < 0.001", 9, INK, "bold", ha="center")

for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {})):
    fig.savefig(os.path.join(HERE, "fig5_v2." + ext), facecolor="white", **kw)
print("saved fig5_v2")
