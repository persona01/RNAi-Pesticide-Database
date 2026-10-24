# -*- coding: utf-8 -*-
"""Six poster figures, base version, rebuilt against the defect list.

Rules enforced in every canvas
 1  vector output (PDF + SVG), matplotlib only
 2  Arial single family, 3 type sizes (11 / 8.5 / 8), tabular numerals
 3  desaturated palette, neutral guide lines, no semantic colour clash
 4  numeric columns right-aligned to shared rules
 5  hairline strokes, capped whiskers, soft weak-evidence tone
 7  no sentences inside the canvas: labels and values only
 8  English only

Data: frozen snapshot v1.0.0 (2026-07-16) + reader suite (10 papers) + assistant review (50 cases).
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Rectangle, Circle, Wedge, FancyArrowPatch

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.abspath(os.path.join(HERE, "..", "database_snapshot"))

INK, MID, FAINT, RULE = "#1F2328", "#5B6169", "#8A9096", "#D8DBDF"
GRID, REF = "#C9CDD2", "#9AA0A6"
C = {"Others": "#8A8F96", "SIGS": "#4E7A5E", "MIGS": "#B46A3C",
     "HIGS": "#4A6E9B", "VIGS": "#7A5C8A"}
DEEP, PALE = "#3C5A78", "#B0B4B8"

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica"],
    "font.size": 8.5, "axes.linewidth": 0.6,
    "pdf.fonttype": 42, "svg.fonttype": "none",
})


def canvas(w_mm, h_mm):
    fig = plt.figure(figsize=(w_mm / 25.4, h_mm / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w_mm)
    ax.set_ylim(h_mm, 0)
    ax.axis("off")
    return fig, ax


def txt(ax, x, y, s, size=8.5, color=INK, weight="normal", ha="left", va="baseline"):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, zorder=6)


def save(fig, name):
    for ext in ("png", "pdf", "svg"):
        fig.savefig(os.path.join(HERE, "%s.%s" % (name, ext)), dpi=300, facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- data
TABLES = ["sigs", "higs", "migs", "vigs", "others"]
LABEL = {"sigs": "SIGS", "higs": "HIGS", "migs": "MIGS", "vigs": "VIGS", "others": "Others"}
FIELDS = [
    ("Target pest", "Target Pest"), ("Pest order", "Pest Order"),
    ("Dev. stage", "Pest Developmental Stage"), ("Target gene", "Target Gene"),
    ("Gene type", "Gene Type"), ("Gene function", "Gene Function"),
    ("RNA type", "RNA Type"), ("RNA length", "RNA Length"),
    ("GC content", "GC Content"), ("RNA sequence", "RNA Pesticide sequence"),
    ("Environment", "Experimental Environment"), ("Duration", "Duration"),
    ("Knockdown eff.", "Knockdown Efficiency"), ("Rel. mRNA level", "Relative mRNA Level"),
    ("Phenotype", "Phenotype"), ("Phenotypic result", "Phenotypic Result"),
    ("Reference", "Reference"), ("DOI", "DOI"),
]
MISSING = {"", "N/A", "NA", "na", "-", "None", "nan"}


def present(s):
    s = s.astype(str).str.strip()
    return ~s.isin(MISSING)


def load():
    tabs = {t: pd.read_csv(os.path.join(SNAP, t + ".csv"), dtype=str,
                           keep_default_na=False, encoding="utf-8-sig") for t in TABLES}
    mat = {}
    for t, df in tabs.items():
        mat[t] = [100.0 * present(df[col]).mean() for _, col in FIELDS]
    allrows = pd.concat(tabs.values(), ignore_index=True)
    overall = [100.0 * present(allrows[col]).mean() for _, col in FIELDS]
    n = {t: len(df) for t, df in tabs.items()}
    return mat, overall, n


MAT, OVERALL, NROWS = load()
TOTAL = sum(NROWS.values())


# ================================================================ F1
def fig1():
    fig, ax = canvas(237, 62)
    txt(ax, 10, 8, "1", 11, FAINT, "bold")
    txt(ax, 17, 8, "Database composition", 11, INK, "bold")

    recs = [("Others", 4974), ("SIGS", 1648), ("MIGS", 369), ("HIGS", 359), ("VIGS", 127)]
    cells = []
    for name, n in recs:
        cells.extend([name] * int(round(n / 100.0)))
    cell, gap, cols = 4.4, 0.75, 15
    for i, name in enumerate(cells[:75]):
        r, c = divmod(i, cols)
        ax.add_patch(Rectangle((10 + c * (cell + gap), 16 + r * (cell + gap)),
                               cell, cell, facecolor=C[name], edgecolor="none"))
    txt(ax, 10, 45, "1 square = 100 records", 8, MID)

    txt(ax, 98, 21.5, "{:,}".format(TOTAL), 17, INK)
    txt(ax, 98, 26.2, "records", 8, MID)
    for i, s in enumerate(["267 pests", "4,729 genes", "2,357 refs", "2,313 DOI"]):
        txt(ax, 98, 32 + i * 4, s, 8, MID)

    lx, ny, py = 146, 196, 218
    txt(ax, lx + 4.6, 17.4, "strategy", 8, MID)
    txt(ax, ny, 17.4, "n", 8, MID, ha="right")
    txt(ax, py, 17.4, "%", 8, MID, ha="right")
    for i, (name, n) in enumerate(recs):
        y = 22.6 + i * 5.6
        ax.add_patch(Rectangle((lx, y - 2.6), 2.9, 2.9, facecolor=C[name], edgecolor="none"))
        txt(ax, lx + 4.6, y, name, 8.5, INK)
        txt(ax, ny, y, "{:,}".format(n), 8.5, MID, ha="right")
        txt(ax, py, y, "{:.1f}".format(100.0 * n / TOTAL), 8.5, MID, ha="right")
    save(fig, "fig1_composition")


# ================================================================ F2
def fig2():
    fig, ax = canvas(237, 82)
    txt(ax, 10, 8, "2", 11, FAINT, "bold")
    txt(ax, 17, 8, "Data flow", 11, INK, "bold")

    stages = [("Literature", "2,357 refs"), ("Extraction", "324 facts"),
              ("Database", "{:,} records".format(TOTAL)), ("Access", "3 paths")]
    xs = [10, 66, 122, 178]
    for (name, sub), x in zip(stages, xs):
        ax.add_patch(Rectangle((x, 22), 48, 24, facecolor="none", edgecolor=RULE, linewidth=0.8))
        txt(ax, x + 24, 32, name, 9.5, INK, "bold", ha="center")
        txt(ax, x + 24, 40, sub, 8, MID, ha="center")
    for x in xs[:-1]:
        ax.add_patch(FancyArrowPatch((x + 48.6, 34), (x + 54.8, 34), arrowstyle="-|>",
                                     mutation_scale=6, color=FAINT, lw=0.7, shrinkA=0, shrinkB=0))

    txt(ax, 10, 56, "Fields", 8, MID)
    chips = [("25 shared", 30), ("46 total", 58), ("31-35 per table", 84)]
    for label, x in chips:
        w = 6.0 + len(label) * 1.65
        ax.add_patch(Rectangle((x, 51.5), w, 6.2, facecolor="none", edgecolor=RULE, linewidth=0.7))
        txt(ax, x + w / 2, 55.6, label, 8, MID, ha="center")

    txt(ax, 10, 70, "Access paths", 8, MID)
    for i, p in enumerate(["Browse", "Sequence", "Ask"]):
        ax.add_patch(Rectangle((30 + i * 26, 65.5), 24, 6.2, facecolor="#F2F4F6", edgecolor="none"))
        txt(ax, 42 + i * 26, 69.6, p, 8.5, INK, ha="center")
    save(fig, "fig2_flow")


# ================================================================ F3
def fig3():
    fig, ax = canvas(237, 156)
    txt(ax, 10, 8, "3", 11, FAINT, "bold")
    txt(ax, 17, 8, "Field completeness", 11, INK, "bold")

    xs = [66, 80, 94, 108, 122]
    for x, t in zip(xs, TABLES):
        txt(ax, x, 17.6, LABEL[t], 8, MID, ha="center")
    txt(ax, 150, 17.6, "overall", 8, MID, ha="right")

    def shade(v):
        a = v / 100.0
        c1, c2 = (0xED, 0xF0, 0xF3), (0x3C, 0x5A, 0x78)
        return tuple((c1[i] + (c2[i] - c1[i]) * a) / 255 for i in range(3))

    cw, ch, top = 12.5, 6.6, 22.0
    for i, (label, _) in enumerate(FIELDS):
        y = top + i * ch
        txt(ax, 58, y + ch / 2, label, 8.5, INK, ha="right", va="center")
        for x, t in zip(xs, TABLES):
            v = MAT[t][i]
            ax.add_patch(Rectangle((x - cw / 2, y + 0.6), cw, ch - 1.2,
                                   facecolor=shade(v), edgecolor="white", linewidth=0.8))
            txt(ax, x, y + ch / 2, "{:.0f}".format(v), 8,
                "white" if v >= 62 else INK, ha="center", va="center")
        txt(ax, 150, y + ch / 2, "{:.0f}".format(OVERALL[i]), 8.5, MID, ha="right", va="center")

    ly = top + len(FIELDS) * ch + 6
    for k in range(41):
        ax.add_patch(Rectangle((12 + k * 0.95, ly - 2.2), 1.0, 3.4,
                               facecolor=shade(k / 40 * 100), edgecolor="none"))
    txt(ax, 12, ly + 3.8, "0", 8, MID)
    txt(ax, 12 + 40 * 0.95, ly + 3.8, "100", 8, MID, ha="right")
    txt(ax, 58, ly + 0.6, "% of records with a value; N/A counted as missing", 8, MID)
    save(fig, "fig3_completeness")


# ================================================================ F4
ROWS4 = [
    ("Target pest", 16, 100.0, 80.6, 100.0), ("RNA type", 10, 100.0, 72.2, 100.0),
    ("Feeding material", 11, 100.0, 74.1, 100.0), ("Target gene", 46, 95.7, 85.5, 98.8),
    ("Delivery material", 16, 93.8, 71.7, 98.9), ("Dosage", 30, 93.3, 78.7, 98.2),
    ("RNA length", 14, 92.9, 68.5, 98.7), ("Rel. mRNA level", 48, 87.5, 75.3, 94.1),
    ("Duration", 16, 87.5, 64.0, 96.5), ("Phenotypic result", 52, 86.5, 74.7, 93.3),
    ("Gene function", 21, 81.0, 60.0, 92.3), ("Application method", 4, 75.0, 30.1, 95.4),
]


def fig4():
    fig, ax = canvas(237, 150)
    txt(ax, 10, 8, "4", 11, FAINT, "bold")
    txt(ax, 17, 8, "Per-column recall, 95% CI", 11, INK, "bold")

    px0, px1, top, rh = 96, 182, 22.0, 8.4
    axb = fig.add_axes([px0 / 237, (150 - (top + rh * len(ROWS4))) / 150,
                        (px1 - px0) / 237, (rh * len(ROWS4)) / 150])
    axb.set_xlim(0, 100)
    axb.set_ylim(len(ROWS4), 0)
    axb.set_facecolor("none")
    for s in ("top", "right", "left"):
        axb.spines[s].set_visible(False)
    axb.spines["bottom"].set_color(GRID)
    axb.spines["bottom"].set_linewidth(0.6)
    axb.set_yticks([])
    axb.set_xticks([0, 25, 50, 75, 100])
    axb.tick_params(axis="x", colors=MID, labelsize=8, length=2.5, width=0.6, pad=2)
    axb.tick_params(axis="y", length=0)
    axb.axvline(90.7, color=REF, lw=0.7, ls=(0, (4, 2.5)), zorder=1)
    axb.text(90.7, -0.5, "90.7", fontsize=7.5, color=MID, ha="center", va="bottom")

    txt(ax, 92, 19.4, "GPT-5.6", 8, MID, ha="right")
    txt(ax, 196, 19.4, "%", 8, MID, ha="right")
    txt(ax, 214, 19.4, "n", 8, MID, ha="right")

    for i, (name, n, p, lo, hi) in enumerate(ROWS4):
        weak = n < 10
        col = PALE if weak else DEEP
        lab = FAINT if weak else INK
        axb.plot([lo, hi], [i + 0.5] * 2, color=col, lw=1.1, solid_capstyle="butt", zorder=3)
        for xx in (lo, hi):
            axb.plot([xx, xx], [i + 0.5 - 0.15, i + 0.5 + 0.15], color=col, lw=1.1, zorder=3)
        axb.plot([p], [i + 0.5], marker="o", ms=3.1, color=col, mec="none", zorder=4)
        y = top + rh * i + rh / 2 + 0.6
        txt(ax, 93, y, name, 8.5, lab, ha="right")
        txt(ax, 196, y, "{:.1f}".format(p), 8.5, lab, ha="right")
        txt(ax, 214, y, "{:,}".format(n), 8.5, FAINT, ha="right")

    txt(ax, (px0 + px1) / 2, top + rh * len(ROWS4) + 7.5, "Recall (%)", 8, MID, ha="center")
    save(fig, "fig4_recall")


# ================================================================ F5
ROWS5 = [
    ("Out of scope", 0.90, 0.35), ("Single entity", 0.72, 0.00), ("Concept", 0.70, 0.85),
    ("Aggregate", 0.60, 0.05), ("Simple multitask", 0.50, 0.40), ("Cross-table", 0.40, 0.00),
    ("Single field", 0.39, 0.00), ("Normalization", 0.25, 0.25),
]


def fig5():
    fig, ax = canvas(237, 120)
    txt(ax, 10, 8, "5", 11, FAINT, "bold")
    txt(ax, 17, 8, "Assistant score by question type", 11, INK, "bold")

    px0, px1, top, rh = 78, 176, 22.0, 9.6
    axb = fig.add_axes([px0 / 237, (120 - (top + rh * len(ROWS5))) / 120,
                        (px1 - px0) / 237, (rh * len(ROWS5)) / 120])
    axb.set_xlim(-0.025, 1.025)
    axb.set_ylim(len(ROWS5), 0)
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
    axb.text(0.75, -0.5, "0.75", fontsize=7.5, color=MID, ha="center", va="bottom")

    txt(ax, 196, 19.4, "with DB", 8, MID, ha="right")
    txt(ax, 218, 19.4, "no tool", 8, MID, ha="right")

    for i, (name, v16, nt) in enumerate(ROWS5):
        y = i + 0.5
        axb.plot([nt, v16], [y, y], color=RULE, lw=1.2, zorder=2, solid_capstyle="round")
        axb.plot([nt], [y], marker="o", ms=3.4, color=PALE, mec="none", zorder=3)
        axb.plot([v16], [y], marker="o", ms=3.4, color=DEEP, mec="none", zorder=4)
        yy = top + rh * i + rh / 2 + 0.6
        txt(ax, 74, yy, name, 8.5, INK, ha="right")
        txt(ax, 196, yy, "{:.2f}".format(v16), 8.5, INK, ha="right")
        txt(ax, 218, yy, "{:.2f}".format(nt), 8.5, MID, ha="right")

    txt(ax, (px0 + px1) / 2, top + rh * len(ROWS5) + 7.5, "Mean user score", 8, MID, ha="center")
    save(fig, "fig5_assistant")


# ================================================================ F6
CAPS = [
    ("Curated records", True), ("Species coverage", True), ("Sequence-level records", True),
    ("Literature provenance", True), ("Natural-language query", True),
    ("Automated extraction", True), ("Bulk export", True), ("Public API", False),
]


def fig6():
    fig, ax = canvas(237, 140)
    txt(ax, 10, 8, "6", 11, FAINT, "bold")
    txt(ax, 17, 8, "Capability comparison", 11, INK, "bold")

    cols = [112, 142, 172, 202]
    heads = ["This resource", "Resource A", "Resource B", "Resource C"]
    for x, h in zip(cols, heads):
        txt(ax, x, 18, h, 8, MID, ha="center")
        ax.plot([x, x], [22, 118], color="#EEF0F2", lw=0.8, zorder=1)

    top, rh = 26.0, 10.5
    for i, (name, yes) in enumerate(CAPS):
        y = top + i * rh
        txt(ax, 104, y + 0.6, name, 8.5, INK, ha="right")
        ax.add_patch(Circle((cols[0], y - 0.4), 2.1,
                            facecolor=DEEP if yes else "white",
                            edgecolor=DEEP, linewidth=0.9))
        for x in cols[1:]:
            txt(ax, x, y + 0.6, "\u00b7", 8.5, "#A8AEB4", ha="center")

    ly = top + len(CAPS) * rh + 5
    ax.add_patch(Circle((14, ly - 1.0), 2.1, facecolor=DEEP, edgecolor=DEEP, linewidth=0.9))
    txt(ax, 18.6, ly, "supported", 8, MID)
    ax.add_patch(Circle((46, ly - 1.0), 2.1, facecolor="white", edgecolor=DEEP, linewidth=0.9))
    txt(ax, 50.6, ly, "absent", 8, MID)
    txt(ax, 74, ly, "\u00b7 to verify", 8, FAINT)
    save(fig, "fig6_compare")


if __name__ == "__main__":
    fig1(); fig2(); fig3(); fig4(); fig5(); fig6()
    print("rendered six figures")
