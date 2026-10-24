# -*- coding: utf-8 -*-
"""Figure 1 (v2) - within-database data distribution, four panels.

Panel a  target gene class        (multi-label)
Panel b  RNA modality
Panel c  developmental stage      (multi-label)
Panel d  induction strategy       (table of origin, exact partition)

Canvas rules
  1  vector output (PDF + SVG) alongside PNG
  2  Arial only; three type sizes (11 / 8.5 / 8); tabular numerals
  3  one hue for measured bars, pale for residual categories
  4  hairline guide grid, floating vertical axis at the baseline
  5  value labels are counts; the axis carries the share in percent
  6  no sentences, no captions, no Chinese inside the canvas

Every number is computed from the frozen snapshot v1.0.0 (2026-07-16).
The companion CSV (fig1_v2_stats.csv) is written by the same run.
"""
import os
import csv
import math
import re
import collections

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.abspath(os.path.join(HERE, "..", "database_snapshot"))

INK, MID, REF, RULE = "#1F2328", "#5B6169", "#9AA0A6", "#D8DBDF"
GRID = "#ECEFF1"
DEEP, PALE = "#3C5A78", "#B0B4B8"

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica"],
    "font.size": 8.5, "axes.linewidth": 0.6,
    "pdf.fonttype": 42, "svg.fonttype": "none",
})

# ---------------------------------------------------------------- data
TABLES = ["sigs", "higs", "migs", "vigs", "others"]
NAME = {"sigs": "SIGS", "higs": "HIGS", "migs": "MIGS", "vigs": "VIGS", "others": "Others"}
BLANK = {"", "N/A", "NA", "na", "n/a", "-", "None", "nan", "NaN"}

TABS = {t: pd.read_csv(os.path.join(SNAP, t + ".csv"), dtype=str, keep_default_na=False,
                       encoding="utf-8-sig") for t in TABLES}
ALL = pd.concat(TABS.values(), ignore_index=True)
N = len(ALL)


def labels(col):
    """Split comma/semicolon lists into per-record label sets, dropping blanks."""
    out = []
    for v in ALL[col].astype(str):
        parts = [p.strip() for p in re.split(r"[,;]", v)]
        out.append([p for p in parts if p not in BLANK])
    return out


# -- a. gene class (two malformed one-off strings folded into their parent class)
GENE_FIX = {"AChE: Nervous system": "Nervous system", "EcR: Metamorphosis": "Metamorphosis"}
gene = collections.Counter()
for row in labels("Gene Type"):
    for g in row:
        gene[GENE_FIX.get(g, g)] += 1
GENE_FOLD = ["Sex determination", "Circadian"]          # < 100 records -> residual
gene_rows = [(k, v) for k, v in gene.items() if k not in GENE_FOLD]
resid = gene["Other"] + sum(gene[k] for k in GENE_FOLD)
gene_rows = [(k, v) for k, v in gene_rows if k != "Other"]
gene_rows.sort(key=lambda r: -r[1])
gene_rows.append(("Other", resid))
GENE_UNASSIGNED = sum(1 for r in labels("Gene Type") if not r)

# -- b. RNA modality
rna = collections.Counter()
for row in labels("RNA Type"):
    for g in row:
        rna[g] += 1
RNA_MAIN = ["dsRNA", "siRNA", "hpRNA", "miRNA"]
rna_rows = [(k, rna[k]) for k in RNA_MAIN]
rna_rows.append(("Other modalities", sum(v for k, v in rna.items() if k not in RNA_MAIN)))
RNA_UNASSIGNED = sum(1 for r in labels("RNA Type") if not r)


# -- c. developmental stage, instar text collapsed onto five life stages
def stage_key(s):
    t = s.lower()
    if "cell line" in t:
        return "Cell line"
    if "egg" in t or "embryo" in t:
        return "Egg"
    if "pupa" in t:
        return "Pupa"
    if "adult" in t:
        return "Adult"
    if "larva" in t or "nymph" in t:
        return "Larva/Nymph"
    return None


stage = collections.Counter()
stage_unmapped = 0
for row in labels("Pest Developmental Stage"):
    keys = {stage_key(p) for p in row}
    keys.discard(None)
    if not keys:
        stage_unmapped += 1
    for k in keys:
        stage[k] += 1
STAGE_ORDER = ["Larva/Nymph", "Adult", "Pupa", "Egg", "Cell line"]
stage_rows = [(k, stage[k]) for k in STAGE_ORDER]

# -- d. induction strategy = table of origin
strat_rows = sorted([(NAME[t], len(TABS[t])) for t in TABLES], key=lambda r: -r[1])

PANELS = [
    ("a", "Target gene class", gene_rows, "multi-label"),
    ("b", "RNA modality", rna_rows, ""),
    ("c", "Developmental stage", stage_rows, "multi-label"),
    ("d", "Induction strategy", strat_rows, ""),
]
RESIDUAL = {"Other", "Other modalities"}

# ---------------------------------------------------------------- drawing
W, H = 237.0, 168.0
fig = plt.figure(figsize=(W / 25.4, H / 25.4))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(H, 0)
ax.axis("off")


def txt(x, y, s, size=8, color=INK, weight="normal", ha="left", va="baseline"):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight,
            ha=ha, va=va, zorder=6)


def panel(letter, title, rows, note, lx, x0, x1, y0, pitch, xmax, ticks,
          title_y, ox=10.0, note_x=None):
    """One horizontal bar panel. lx = right edge of the label column."""
    txt(ox, title_y, letter, 8.5, INK, "bold")
    txt(ox + 6.5, title_y, title, 8.5, INK, "bold")
    if note:
        txt(note_x if note_x is not None else x1, title_y, note, 8, REF, ha="right")

    top = y0 - pitch * 0.75
    bot = y0 + (len(rows) - 1) * pitch + pitch * 0.75

    for t in ticks:
        xx = x0 + (x1 - x0) * t / xmax
        ax.plot([xx, xx], [top, bot], color=GRID, lw=0.35, zorder=1)

    # floating axis
    ax.plot([x0, x0], [top, bot], color=RULE, lw=0.6, zorder=3, solid_capstyle="butt")
    ty2 = bot + 2.2
    ax.plot([x0, x0], [bot, bot + 1.3], color=RULE, lw=0.6, zorder=3)

    for i, (label, n) in enumerate(rows):
        yc = y0 + i * pitch
        txt(lx, yc, label, 8, INK, ha="right", va="center")
        share = 100.0 * n / N
        w = (x1 - x0) * share / xmax
        col = PALE if label in RESIDUAL else DEEP
        ax.add_patch(Rectangle((x0, yc - pitch * 0.275), w, pitch * 0.55,
                               facecolor=col, edgecolor="none", zorder=4))
        label_txt = "{:,}".format(n)
        if w > 0.80 * (x1 - x0) and col == DEEP:
            txt(x0 + w - 1.6, yc, label_txt, 8, "white", ha="right", va="center")
        else:
            txt(x0 + w + 1.8, yc, label_txt, 8, MID, va="center")

    for t in ticks:
        xx = x0 + (x1 - x0) * t / xmax
        ax.plot([xx, xx], [bot, bot + 1.3], color=RULE, lw=0.6, zorder=3)
        txt(xx, bot + 4.6, ("%d" % t), 8, MID, ha="center")
    return bot + 4.6


def shares(rows):
    total = sum(n for _, n in rows)
    return [100.0 * n / total for _, n in rows]


# header
txt(10, 8.6, "1", 11, REF, "bold")
txt(17, 8.6, "Data distribution", 11, INK, "bold")
txt(227, 8.6, "n = {:,} records".format(N), 8, MID, ha="right")

# a
panel("a", "Target gene class", gene_rows, "multi-label",
      52.0, 56.0, 206.0, 22.0, 3.5, 25.0, [0, 5, 10, 15, 20, 25],
      title_y=17.5, note_x=227.0)

# b / c
panel("b", "RNA modality", rna_rows, "",
      44.0, 47.0, 108.0, 92.0, 4.2, 100.0, [0, 20, 40, 60, 80, 100],
      title_y=87.5)
panel("c", "Developmental stage", stage_rows, "multi-label",
      158.0, 161.0, 222.0, 92.0, 4.2, 100.0, [0, 20, 40, 60, 80, 100],
      title_y=87.5, ox=120.0, note_x=227.0)

# d
bot_d = panel("d", "Induction strategy", strat_rows, "",
              50.0, 53.0, 198.0, 130.0, 4.2, 100.0, [0, 20, 40, 60, 80, 100],
              title_y=125.5)

txt(118.5, bot_d + 7.4, "share of records (%)", 8, REF, ha="center")

for ext in ("png", "pdf", "svg"):
    fig.savefig(os.path.join(HERE, "fig1_v2.%s" % ext), dpi=300, facecolor="white")
plt.close(fig)

# ---------------------------------------------------------------- statistics table
out = os.path.join(HERE, "fig1_v2_stats.csv")
with open(out, "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh)
    w.writerow(["panel", "panel_title", "category", "n_records",
                "pct_of_7477", "kind", "denominator_note"])
    DEN = {
        "a": "share of all records; a record may carry two gene classes (149 records)",
        "b": "share of all records; one record carries two RNA types",
        "c": "share of all records; a record may carry several life stages (367 records)",
        "d": "share of all records; each record sits in exactly one table",
    }
    for (letter, title, rows, _note) in PANELS:
        for label, n in rows:
            w.writerow([letter, title, label, n, "%.2f" % (100.0 * n / N),
                        "residual" if label in RESIDUAL else "category", DEN[letter]])
        if letter == "a":
            w.writerow(["a", title, "not assigned", GENE_UNASSIGNED,
                        "%.2f" % (100.0 * GENE_UNASSIGNED / N), "unassigned", DEN["a"]])
        if letter == "b":
            w.writerow(["b", title, "not assigned", RNA_UNASSIGNED,
                        "%.2f" % (100.0 * RNA_UNASSIGNED / N), "unassigned", DEN["b"]])
        if letter == "c":
            w.writerow(["c", title, "not assigned", stage_unmapped,
                        "%.2f" % (100.0 * stage_unmapped / N), "unassigned", DEN["c"]])

# ---- console report used while assembling the manuscript
print("records:", N)
for letter, title, rows, _ in PANELS:
    print("\n[%s] %s" % (letter, title))
    for label, n in rows:
        print("   %-26s %5d  %5.1f%%" % (label, n, 100.0 * n / N))
print("\nunassigned: gene %d | rna %d | stage %d" % (GENE_UNASSIGNED, RNA_UNASSIGNED, stage_unmapped))
print("gene labels:", sum(n for _, n in gene_rows), "of", N, "records")
print("stage labels:", sum(n for _, n in stage_rows))
print("strategy sum:", sum(n for _, n in strat_rows))
print("written:", os.path.basename(out))
