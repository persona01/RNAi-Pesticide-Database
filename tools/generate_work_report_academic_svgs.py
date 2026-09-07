from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import (
    Arc,
    Circle,
    Ellipse,
    FancyArrowPatch,
    FancyBboxPatch,
    PathPatch,
    Polygon,
    Rectangle,
)
from matplotlib.path import Path as MplPath


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "work_report_assets_20260730" / "reference_paper_redesign"
PREVIEW = ROOT / "tmp" / "work_report_svg_previews"
OUT.mkdir(parents=True, exist_ok=True)
PREVIEW.mkdir(parents=True, exist_ok=True)

FONT = "Arial"
INK = "#18242D"
TEXT = "#34434D"
MUTED = "#6B7780"
GRID = "#D8DEE2"
PALE = "#F4F6F6"
READER = "#087E83"
READER_LIGHT = "#E1F0F0"
ASSIST = "#326BA8"
ASSIST_LIGHT = "#E4EDF6"
DATA = "#A8732A"
DATA_LIGHT = "#F4EBDC"
HUMAN = "#74599B"
HUMAN_LIGHT = "#EEE8F4"
WARN = "#B85B4F"
WARN_LIGHT = "#F6E8E5"
GRAY = "#7E8992"
GRAY_LIGHT = "#EDF0F2"


def configure_rc() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": [FONT, "DejaVu Sans"],
            "font.size": 9,
            "axes.labelsize": 9,
            "axes.titlesize": 10,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "axes.linewidth": 0.8,
            "xtick.direction": "out",
            "ytick.direction": "out",
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "svg.fonttype": "none",
            "savefig.facecolor": "white",
        }
    )


def save(fig: plt.Figure, name: str) -> None:
    fig.savefig(OUT / f"{name}.svg", format="svg", transparent=False)
    fig.savefig(PREVIEW / f"{name}.png", dpi=180, facecolor="white")
    plt.close(fig)


def clean_axis(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(INK)
    ax.spines["bottom"].set_color(INK)
    ax.tick_params(colors=TEXT, length=3)


def add_panel_letter(ax: plt.Axes, letter: str) -> None:
    ax.text(
        -0.08,
        1.06,
        letter,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=13,
        fontweight="bold",
        color=INK,
        clip_on=False,
    )


def multiline_text(
    ax: plt.Axes,
    x: float,
    y: float,
    text: str,
    size: float = 8.5,
    color: str = INK,
    weight: str = "normal",
    ha: str = "center",
    va: str = "center",
    linespacing: float = 1.15,
) -> None:
    ax.text(
        x,
        y,
        text,
        ha=ha,
        va=va,
        fontsize=size,
        color=color,
        fontweight=weight,
        linespacing=linespacing,
        fontfamily=FONT,
    )


def rounded_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    face: str = "white",
    edge: str = GRAY,
    lw: float = 1.2,
    radius: float = 0.12,
    linestyle: str = "-",
) -> FancyBboxPatch:
    p = FancyBboxPatch(
        (x - w / 2, y - h / 2),
        w,
        h,
        boxstyle=f"round,pad=0.02,rounding_size={radius}",
        facecolor=face,
        edgecolor=edge,
        linewidth=lw,
        linestyle=linestyle,
    )
    ax.add_patch(p)
    return p


def hex_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    face: str,
    edge: str,
    lw: float = 1.2,
) -> Polygon:
    d = min(w * 0.10, h * 0.28)
    pts = [
        (x - w / 2 + d, y - h / 2),
        (x + w / 2 - d, y - h / 2),
        (x + w / 2, y),
        (x + w / 2 - d, y + h / 2),
        (x - w / 2 + d, y + h / 2),
        (x - w / 2, y),
    ]
    p = Polygon(pts, closed=True, facecolor=face, edgecolor=edge, linewidth=lw)
    ax.add_patch(p)
    return p


def diamond(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    face: str,
    edge: str,
    lw: float = 1.25,
) -> Polygon:
    p = Polygon(
        [(x, y + h / 2), (x + w / 2, y), (x, y - h / 2), (x - w / 2, y)],
        closed=True,
        facecolor=face,
        edgecolor=edge,
        linewidth=lw,
    )
    ax.add_patch(p)
    return p


def arrow(
    ax: plt.Axes,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: str = INK,
    lw: float = 1.25,
    style: str = "-|>",
    linestyle: str = "-",
) -> None:
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1),
            (x2, y2),
            arrowstyle=style,
            mutation_scale=11,
            linewidth=lw,
            color=color,
            linestyle=linestyle,
            shrinkA=0,
            shrinkB=0,
        )
    )


def branch_down(
    ax: plt.Axes,
    source: tuple[float, float],
    targets: list[tuple[float, float]],
    junction_y: float,
    color: str = INK,
    lw: float = 1.15,
) -> None:
    sx, sy = source
    ax.plot([sx, sx], [sy, junction_y], color=color, lw=lw)
    xs = [x for x, _ in targets]
    ax.plot([min(xs), max(xs)], [junction_y, junction_y], color=color, lw=lw)
    for tx, ty in targets:
        arrow(ax, tx, junction_y, tx, ty, color=color, lw=lw)


def merge_down(
    ax: plt.Axes,
    sources: list[tuple[float, float]],
    target: tuple[float, float],
    junction_y: float,
    color: str = INK,
    lw: float = 1.15,
) -> None:
    xs = [x for x, _ in sources]
    for sx, sy in sources:
        ax.plot([sx, sx], [sy, junction_y], color=color, lw=lw)
    ax.plot([min(xs), max(xs)], [junction_y, junction_y], color=color, lw=lw)
    tx, ty = target
    arrow(ax, tx, junction_y, tx, ty, color=color, lw=lw)


def icon_rna(ax: plt.Axes, x: float, y: float, s: float, color: str = READER) -> None:
    t = np.linspace(-1, 1, 80)
    xx = x + t * s
    y1 = y + 0.22 * s * np.sin(t * math.pi * 2)
    y2 = y - 0.22 * s * np.sin(t * math.pi * 2)
    ax.plot(xx, y1, color=color, lw=1.25)
    ax.plot(xx, y2, color=color, lw=1.25)
    for ti in np.linspace(-0.9, 0.9, 8):
        xa = x + ti * s
        ya = y + 0.22 * s * math.sin(ti * math.pi * 2)
        yb = y - 0.22 * s * math.sin(ti * math.pi * 2)
        ax.plot([xa, xa], [ya, yb], color=color, lw=0.7)


def icon_document(ax: plt.Axes, x: float, y: float, s: float, color: str = DATA) -> None:
    for dx, dy in [(-0.16, 0.10), (-0.08, 0.05)]:
        ax.add_patch(
            Rectangle(
                (x + dx * s - 0.38 * s, y + dy * s - 0.48 * s),
                0.76 * s,
                0.96 * s,
                facecolor="white",
                edgecolor=color,
                linewidth=0.8,
            )
        )
    ax.add_patch(
        Rectangle(
            (x - 0.38 * s, y - 0.48 * s),
            0.76 * s,
            0.96 * s,
            facecolor="white",
            edgecolor=color,
            linewidth=1.1,
        )
    )
    for yy, ww in [(0.22, 0.48), (0.02, 0.54), (-0.18, 0.42)]:
        ax.plot(
            [x - 0.25 * s, x + (-0.25 + ww) * s],
            [y + yy * s, y + yy * s],
            color=color,
            lw=0.8,
        )


def icon_shield(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    verts = [
        (x, y + 0.48 * s),
        (x + 0.38 * s, y + 0.28 * s),
        (x + 0.30 * s, y - 0.24 * s),
        (x, y - 0.50 * s),
        (x - 0.30 * s, y - 0.24 * s),
        (x - 0.38 * s, y + 0.28 * s),
        (x, y + 0.48 * s),
    ]
    codes = [
        MplPath.MOVETO,
        MplPath.LINETO,
        MplPath.LINETO,
        MplPath.LINETO,
        MplPath.LINETO,
        MplPath.LINETO,
        MplPath.CLOSEPOLY,
    ]
    ax.add_patch(
        PathPatch(MplPath(verts, codes), facecolor="white", edgecolor=color, lw=1.1)
    )
    ax.plot(
        [x - 0.16 * s, x - 0.03 * s, x + 0.20 * s],
        [y, y - 0.14 * s, y + 0.18 * s],
        color=color,
        lw=1.4,
    )


def icon_queue(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    for i in range(3):
        yy = y + (0.24 - i * 0.24) * s
        rounded_box(ax, x - 0.05 * i * s, yy, 0.95 * s, 0.22 * s, "white", color, 0.8, 0.05)
    ax.add_patch(Circle((x + 0.43 * s, y - 0.38 * s), 0.22 * s, facecolor="white", edgecolor=color, lw=1))
    ax.plot([x + 0.43 * s, x + 0.43 * s], [y - 0.38 * s, y - 0.25 * s], color=color, lw=0.9)
    ax.plot([x + 0.43 * s, x + 0.53 * s], [y - 0.38 * s, y - 0.43 * s], color=color, lw=0.9)


def icon_gear(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    ax.add_patch(Circle((x, y), 0.35 * s, facecolor="white", edgecolor=color, lw=1.1))
    ax.add_patch(Circle((x, y), 0.12 * s, facecolor="white", edgecolor=color, lw=1.0))
    for a in np.linspace(0, 2 * math.pi, 8, endpoint=False):
        x1, y1 = x + math.cos(a) * 0.35 * s, y + math.sin(a) * 0.35 * s
        x2, y2 = x + math.cos(a) * 0.49 * s, y + math.sin(a) * 0.49 * s
        ax.plot([x1, x2], [y1, y2], color=color, lw=1.2)


def icon_funnel(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    pts = [
        (x - 0.55 * s, y + 0.38 * s),
        (x + 0.55 * s, y + 0.38 * s),
        (x + 0.16 * s, y - 0.08 * s),
        (x + 0.16 * s, y - 0.46 * s),
        (x - 0.16 * s, y - 0.46 * s),
        (x - 0.16 * s, y - 0.08 * s),
    ]
    ax.add_patch(Polygon(pts, closed=True, facecolor="white", edgecolor=color, lw=1.1))


def icon_window(ax: plt.Axes, x: float, y: float, s: float, color: str, slot: int) -> None:
    ax.add_patch(
        Rectangle((x - 0.43 * s, y - 0.52 * s), 0.86 * s, 1.04 * s, facecolor="white", edgecolor=color, lw=1)
    )
    for i in range(4):
        yy = y + (0.29 - i * 0.18) * s
        ax.plot([x - 0.30 * s, x + 0.30 * s], [yy, yy], color=color, lw=0.6)
    hy = y + (0.29 - slot * 0.18) * s
    ax.add_patch(Rectangle((x - 0.31 * s, hy - 0.06 * s), 0.62 * s, 0.12 * s, facecolor=READER_LIGHT, edgecolor="none"))


def icon_chip(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    rounded_box(ax, x, y, 0.78 * s, 0.64 * s, "white", color, 1.0, 0.08)
    icon_rna(ax, x, y, 0.28 * s, color)
    for t in np.linspace(-0.24, 0.24, 4):
        ax.plot([x - 0.49 * s, x - 0.39 * s], [y + t * s, y + t * s], color=color, lw=0.8)
        ax.plot([x + 0.39 * s, x + 0.49 * s], [y + t * s, y + t * s], color=color, lw=0.8)


def icon_insect(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    ax.add_patch(Ellipse((x, y), 0.34 * s, 0.60 * s, facecolor="white", edgecolor=color, lw=1.0))
    ax.add_patch(Circle((x, y + 0.38 * s), 0.13 * s, facecolor="white", edgecolor=color, lw=1.0))
    for dy in (-0.16, 0.04, 0.23):
        ax.plot([x - 0.16 * s, x - 0.42 * s], [y + dy * s, y + (dy - 0.10) * s], color=color, lw=0.8)
        ax.plot([x + 0.16 * s, x + 0.42 * s], [y + dy * s, y + (dy - 0.10) * s], color=color, lw=0.8)
    ax.plot([x - 0.06 * s, x - 0.18 * s], [y + 0.48 * s, y + 0.66 * s], color=color, lw=0.7)
    ax.plot([x + 0.06 * s, x + 0.18 * s], [y + 0.48 * s, y + 0.66 * s], color=color, lw=0.7)


def icon_leaf(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    ax.add_patch(
        Ellipse(
            (x, y),
            0.92 * s,
            0.56 * s,
            angle=32,
            facecolor="white",
            edgecolor=color,
            lw=1.0,
        )
    )
    ax.plot(
        [x - 0.34 * s, x + 0.34 * s],
        [y - 0.22 * s, y + 0.22 * s],
        color=color,
        lw=0.8,
    )


def icon_effect(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    ax.plot([x - 0.45 * s, x - 0.45 * s, x + 0.48 * s], [y + 0.42 * s, y - 0.42 * s, y - 0.42 * s], color=color, lw=0.8)
    xx = np.linspace(-0.35, 0.38, 30)
    yy = 0.25 - 0.52 / (1 + np.exp(-8 * xx))
    ax.plot(x + xx * s, y + yy * s, color=color, lw=1.3)
    icon_insect(ax, x + 0.32 * s, y + 0.27 * s, 0.30 * s, color)


def icon_cards(ax: plt.Axes, x: float, y: float, s: float, color: str, mark: str = "") -> None:
    for dx, dy in [(-0.15, 0.10), (-0.07, 0.05), (0, 0)]:
        rounded_box(ax, x + dx * s, y + dy * s, 0.78 * s, 0.84 * s, "white", color, 0.85, 0.06)
    for yy in (0.20, 0.02, -0.16):
        ax.plot([x - 0.25 * s, x + 0.22 * s], [y + yy * s, y + yy * s], color=color, lw=0.65)
    if mark == "check":
        ax.plot([x + 0.08 * s, x + 0.20 * s, x + 0.38 * s], [y - 0.28 * s, y - 0.40 * s, y - 0.12 * s], color=color, lw=1.5)
    elif mark == "review":
        ax.add_patch(Circle((x + 0.28 * s, y - 0.28 * s), 0.16 * s, facecolor="white", edgecolor=color, lw=1.0))
        ax.plot([x + 0.39 * s, x + 0.52 * s], [y - 0.40 * s, y - 0.53 * s], color=color, lw=1.1)
    elif mark == "warning":
        ax.add_patch(Polygon([(x + 0.20 * s, y - 0.48 * s), (x + 0.52 * s, y - 0.48 * s), (x + 0.36 * s, y - 0.14 * s)], closed=True, facecolor="white", edgecolor=color, lw=1.0))
        multiline_text(ax, x + 0.36 * s, y - 0.38 * s, "!", 7, color, "bold")


def icon_database(ax: plt.Axes, x: float, y: float, s: float, color: str, lock: bool = False) -> None:
    ax.add_patch(Rectangle((x - 0.46 * s, y - 0.38 * s), 0.92 * s, 0.72 * s, facecolor="white", edgecolor=color, lw=1.0))
    ax.add_patch(Ellipse((x, y + 0.34 * s), 0.92 * s, 0.30 * s, facecolor="white", edgecolor=color, lw=1.0))
    ax.add_patch(Arc((x, y - 0.38 * s), 0.92 * s, 0.30 * s, theta1=180, theta2=360, color=color, lw=1.0))
    ax.add_patch(Arc((x, y - 0.02 * s), 0.92 * s, 0.25 * s, theta1=180, theta2=360, color=color, lw=0.7))
    if lock:
        ax.add_patch(Rectangle((x + 0.18 * s, y - 0.48 * s), 0.30 * s, 0.27 * s, facecolor="white", edgecolor=color, lw=0.9))
        ax.add_patch(Arc((x + 0.33 * s, y - 0.20 * s), 0.22 * s, 0.28 * s, theta1=0, theta2=180, color=color, lw=0.9))


def icon_person(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    ax.add_patch(Circle((x, y + 0.36 * s), 0.17 * s, facecolor="white", edgecolor=color, lw=1.0))
    ax.add_patch(Arc((x, y - 0.12 * s), 0.78 * s, 0.78 * s, theta1=30, theta2=150, color=color, lw=1.1))
    ax.plot([x - 0.30 * s, x - 0.42 * s], [y - 0.02 * s, y - 0.45 * s], color=color, lw=0.9)
    ax.plot([x + 0.30 * s, x + 0.42 * s], [y - 0.02 * s, y - 0.45 * s], color=color, lw=0.9)


def icon_chat(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    rounded_box(ax, x, y, 1.00 * s, 0.68 * s, "white", color, 1.0, 0.12)
    ax.add_patch(Polygon([(x - 0.22 * s, y - 0.34 * s), (x - 0.08 * s, y - 0.34 * s), (x - 0.18 * s, y - 0.52 * s)], closed=True, facecolor="white", edgecolor=color, lw=0.9))
    icon_rna(ax, x, y, 0.30 * s, color)


def icon_plan(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    ax.add_patch(Circle((x, y + 0.38 * s), 0.10 * s, facecolor="white", edgecolor=color, lw=1.0))
    ax.plot([x, x], [y + 0.28 * s, y], color=color, lw=1.0)
    ax.plot([x - 0.36 * s, x + 0.36 * s], [y, y], color=color, lw=1.0)
    for xx in (-0.36, 0, 0.36):
        ax.plot([x + xx * s, x + xx * s], [y, y - 0.25 * s], color=color, lw=1.0)
        ax.add_patch(Circle((x + xx * s, y - 0.35 * s), 0.10 * s, facecolor="white", edgecolor=color, lw=1.0))


def icon_sigma(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    multiline_text(ax, x, y, "Σ", 15 * s, color, "normal")
    ax.plot([x + 0.10 * s, x + 0.48 * s], [y + 0.28 * s, y + 0.28 * s], color=color, lw=0.8)
    ax.plot([x + 0.10 * s, x + 0.40 * s], [y, y], color=color, lw=0.8)
    ax.plot([x + 0.10 * s, x + 0.32 * s], [y - 0.28 * s, y - 0.28 * s], color=color, lw=0.8)


def icon_lookup(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    ax.add_patch(Circle((x - 0.08 * s, y + 0.05 * s), 0.30 * s, facecolor="white", edgecolor=color, lw=1.0))
    ax.plot([x + 0.14 * s, x + 0.46 * s], [y - 0.18 * s, y - 0.48 * s], color=color, lw=1.3)
    icon_rna(ax, x - 0.08 * s, y + 0.05 * s, 0.20 * s, color)


def icon_table(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    ax.add_patch(Rectangle((x - 0.48 * s, y - 0.38 * s), 0.96 * s, 0.76 * s, facecolor="white", edgecolor=color, lw=1.0))
    for xx in (-0.16, 0.16):
        ax.plot([x + xx * s, x + xx * s], [y - 0.38 * s, y + 0.38 * s], color=color, lw=0.65)
    for yy in (-0.13, 0.13):
        ax.plot([x - 0.48 * s, x + 0.48 * s], [y + yy * s, y + yy * s], color=color, lw=0.65)


def icon_checklist(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    for i in range(3):
        yy = y + (0.28 - i * 0.28) * s
        ax.add_patch(Rectangle((x - 0.45 * s, yy - 0.08 * s), 0.16 * s, 0.16 * s, facecolor="white", edgecolor=color, lw=0.8))
        ax.plot([x - 0.18 * s, x + 0.42 * s], [yy, yy], color=color, lw=0.8)
    ax.plot([x - 0.42 * s, x - 0.37 * s, x - 0.30 * s], [y + 0.27 * s, y + 0.22 * s, y + 0.34 * s], color=color, lw=1.0)


def icon_answer(ax: plt.Axes, x: float, y: float, s: float, color: str) -> None:
    icon_document(ax, x, y, 0.80 * s, color)
    for i, tag in enumerate(("1", "2")):
        ax.add_patch(Circle((x + (0.20 + i * 0.18) * s, y - 0.30 * s), 0.10 * s, facecolor="white", edgecolor=color, lw=0.8))
        multiline_text(ax, x + (0.20 + i * 0.18) * s, y - 0.30 * s, tag, 5.5 * s, color, "bold")


def draw_reader_workflow() -> None:
    fig = plt.figure(figsize=(9.2, 13.2))
    ax = fig.add_axes([0.035, 0.025, 0.93, 0.95])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 14)
    ax.axis("off")

    multiline_text(ax, 0.35, 13.65, "AI Reader: Evidence-Grounded Extraction of RNAi Experiments", 15, INK, "bold", "left")
    multiline_text(ax, 0.35, 13.25, "Parallel evidence windows preserve document-local context before schema validation.", 9.2, MUTED, "normal", "left")

    # Stage bands.
    for y0, h, label, color in [
        (6.05, 6.75, "DOCUMENT INTAKE AND PARSING", DATA_LIGHT),
        (2.55, 3.25, "PARALLEL EVIDENCE EXTRACTION", READER_LIGHT),
        (-2.48, 4.78, "VALIDATION, PERSISTENCE, AND REVIEW", GRAY_LIGHT),
    ]:
        ax.add_patch(FancyBboxPatch((0.15, y0), 9.70, h, boxstyle="round,pad=0.02,rounding_size=0.12", facecolor=color, edgecolor="none", alpha=0.58))
        multiline_text(ax, 0.35, y0 + h - 0.10, label, 7.1, MUTED, "bold", "left", "top")

    # Input and validation.
    icon_document(ax, 4.60, 12.52, 0.72, DATA)
    icon_rna(ax, 5.45, 12.58, 0.46, READER)
    icon_insect(ax, 5.98, 12.52, 0.34, DATA)
    multiline_text(ax, 5.00, 11.92, "RNAi Research Article (PDF)", 9.3, INK, "bold")
    arrow(ax, 5.00, 11.62, 5.00, 11.25)

    diamond(ax, 5.00, 10.78, 2.60, 0.92, "white", DATA)
    icon_shield(ax, 4.18, 10.78, 0.42, DATA)
    multiline_text(ax, 5.35, 10.78, "Upload\nValidation", 8.6, INK, "bold")
    branch_down(ax, (5.00, 10.32), [(3.95, 9.92), (7.85, 9.92)], 10.10, DATA)
    rounded_box(ax, 3.95, 9.62, 2.55, 0.60, "white", DATA, 1.15, 0.10)
    multiline_text(ax, 3.95, 9.62, "Validated PDF", 8.5, INK, "bold")
    rounded_box(ax, 7.85, 9.62, 2.10, 0.60, "white", GRAY, 1.0, 0.10)
    multiline_text(ax, 7.85, 9.62, "Rejected Upload", 8.1, MUTED, "bold")
    multiline_text(ax, 6.72, 10.02, "invalid", 6.9, MUTED)
    multiline_text(ax, 4.28, 10.02, "valid", 6.9, DATA)

    # Queue, worker, parsing as compact sequence.
    arrow(ax, 3.95, 9.32, 3.95, 8.92)
    rounded_box(ax, 3.95, 8.58, 2.65, 0.66, "white", DATA, 1.05, 0.10)
    icon_queue(ax, 3.12, 8.58, 0.40, DATA)
    multiline_text(ax, 4.30, 8.58, "Queued Extraction Task", 8.0, INK, "bold")
    arrow(ax, 3.95, 8.25, 3.95, 7.85)
    rounded_box(ax, 3.95, 7.50, 2.65, 0.66, "white", DATA, 1.05, 0.10)
    icon_gear(ax, 3.15, 7.50, 0.42, DATA)
    multiline_text(ax, 4.30, 7.50, "Background Worker", 8.0, INK, "bold")
    arrow(ax, 3.95, 7.17, 3.95, 6.79)
    rounded_box(ax, 3.95, 6.45, 2.80, 0.66, "white", DATA, 1.05, 0.10)
    icon_document(ax, 3.08, 6.45, 0.38, DATA)
    multiline_text(ax, 4.32, 6.45, "PDF Text / OCR Parsing", 8.0, INK, "bold")
    arrow(ax, 3.95, 6.12, 3.95, 5.80)

    # Windowing and parallel evidence windows.
    hex_box(ax, 5.00, 5.35, 3.75, 0.78, "white", READER)
    icon_funnel(ax, 3.78, 5.35, 0.44, READER)
    multiline_text(ax, 5.38, 5.35, "Section Filtering and Token Windowing", 8.2, INK, "bold")
    branch_targets = [(2.15, 4.30), (5.00, 4.30), (7.85, 4.30)]
    branch_down(ax, (5.00, 4.96), branch_targets, 4.70, READER)
    for i, (x, y) in enumerate(branch_targets):
        rounded_box(ax, x, y, 2.30, 0.98, "white", READER, 1.1, 0.10)
        icon_window(ax, x - 0.64, y, 0.46, READER, min(i, 2))
        multiline_text(ax, x + 0.25, y, f"Evidence\nWindow {i + 1 if i < 2 else 'n'}", 7.8, INK, "bold")
    merge_down(ax, [(x, 3.81) for x, _ in branch_targets], (5.00, 3.36), 3.57, READER)
    hex_box(ax, 5.00, 3.00, 3.70, 0.72, "white", READER)
    icon_chip(ax, 3.82, 3.00, 0.48, READER)
    multiline_text(ax, 5.35, 3.00, "Schema-Constrained LLM Extraction", 8.2, INK, "bold")
    arrow(ax, 5.00, 2.64, 5.00, 2.30, READER)

    rounded_box(ax, 5.00, 1.96, 3.40, 0.66, "white", READER, 1.1, 0.10)
    icon_cards(ax, 3.98, 1.96, 0.40, READER)
    multiline_text(ax, 5.36, 1.96, "Candidate Evidence Records", 8.2, INK, "bold")
    arrow(ax, 5.00, 1.63, 5.00, 1.33, READER)

    # Evidence contract with RNAi semantic mini-icons.
    rounded_box(ax, 5.00, 0.95, 5.15, 0.72, "white", READER, 1.25, 0.10)
    icon_rna(ax, 3.15, 0.98, 0.30, READER)
    icon_insect(ax, 3.86, 0.97, 0.28, READER)
    icon_leaf(ax, 4.55, 0.97, 0.30, READER)
    icon_effect(ax, 5.35, 0.96, 0.32, READER)
    multiline_text(ax, 6.53, 0.95, "AI Reader V4 Evidence Contract", 8.4, INK, "bold")

    # Outcome branches shown in a compact extension below the main canvas band.
    branch_down(ax, (5.00, 0.59), [(1.80, 0.12), (5.00, 0.12), (8.20, 0.12)], 0.40, READER)
    # These nodes intentionally extend just below y=0; raise plot lower limit for visibility.
    ax.set_ylim(-1.75, 14)
    outcomes = [
        (1.80, "Validated\nRecords", "check", READER),
        (5.00, "Needs Review\nRecords", "review", HUMAN),
        (8.20, "Quarantined\nCandidates", "warning", WARN),
    ]
    for x, label, mark, color in outcomes:
        rounded_box(ax, x, -0.34, 2.35, 0.86, "white", color, 1.1, 0.10)
        icon_cards(ax, x - 0.63, -0.34, 0.35, color, mark)
        multiline_text(ax, x + 0.25, -0.34, label, 7.6, INK, "bold")
    merge_down(ax, [(1.80, -0.77), (5.00, -0.77)], (3.40, -1.28), -1.00, HUMAN)
    rounded_box(ax, 3.40, -1.45, 3.10, 0.62, "white", DATA, 1.0, 0.10)
    icon_database(ax, 2.48, -1.45, 0.34, DATA)
    multiline_text(ax, 3.76, -1.45, "Persisted Candidate Records", 7.7, INK, "bold")
    arrow(ax, 8.20, -0.77, 8.20, -1.13, WARN)
    rounded_box(ax, 8.20, -1.45, 2.15, 0.62, "white", WARN, 1.0, 0.10)
    multiline_text(ax, 8.20, -1.45, "Audit Trail", 7.7, INK, "bold")
    arrow(ax, 3.40, -1.76, 3.40, -2.08, DATA)
    ax.set_ylim(-2.75, 14)
    rounded_box(ax, 3.40, -2.25, 3.10, 0.62, "white", HUMAN, 1.0, 0.10)
    icon_person(ax, 2.48, -2.25, 0.34, HUMAN)
    multiline_text(ax, 3.76, -2.25, "Curator Review Interface", 7.7, INK, "bold")

    save(fig, "01_AI_Reader_workflow")


def draw_assistant_workflow() -> None:
    fig = plt.figure(figsize=(9.2, 13.2))
    ax = fig.add_axes([0.035, 0.025, 0.93, 0.95])
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.8, 14)
    ax.axis("off")

    multiline_text(ax, 0.35, 13.65, "AI Assistant: Evidence-Grounded Retrieval and Answer Generation", 14.3, INK, "bold", "left")
    multiline_text(ax, 0.35, 13.25, "Structured intents cross a deterministic read-only boundary before evidence-based composition.", 9.0, MUTED, "normal", "left")

    for y0, h, label, color in [
        (10.25, 2.55, "CAPABILITY ROUTING", HUMAN_LIGHT),
        (4.65, 5.35, "EVIDENCE RETRIEVAL", ASSIST_LIGHT),
        (-0.45, 4.85, "EVIDENCE ASSESSMENT", DATA_LIGHT),
    ]:
        ax.add_patch(FancyBboxPatch((0.15, y0), 9.70, h, boxstyle="round,pad=0.02,rounding_size=0.12", facecolor=color, edgecolor="none", alpha=0.58))
        multiline_text(ax, 0.35, y0 + h - 0.04, label, 6.8, MUTED, "bold", "left", "top")

    icon_person(ax, 4.25, 12.45, 0.46, HUMAN)
    icon_chat(ax, 5.45, 12.45, 0.58, ASSIST)
    multiline_text(ax, 5.00, 11.86, "Researcher Question", 9.4, INK, "bold")
    arrow(ax, 5.00, 11.58, 5.00, 11.22, HUMAN)
    diamond(ax, 5.00, 10.75, 2.75, 0.92, "white", HUMAN)
    multiline_text(ax, 5.00, 10.75, "Capability Routing", 8.6, INK, "bold")
    branch_down(ax, (5.00, 10.29), [(2.30, 9.78), (7.10, 9.78)], 10.02, HUMAN)
    rounded_box(ax, 2.30, 9.42, 2.70, 0.72, "white", HUMAN, 1.1, 0.10)
    icon_chat(ax, 1.47, 9.42, 0.38, HUMAN)
    multiline_text(ax, 2.70, 9.42, "Concept or\nProduct Help", 7.7, INK, "bold")
    rounded_box(ax, 7.10, 9.42, 3.10, 0.72, "white", ASSIST, 1.1, 0.10)
    icon_database(ax, 6.12, 9.42, 0.34, ASSIST, True)
    multiline_text(ax, 7.50, 9.42, "Database or Mixed Query", 7.9, INK, "bold")
    arrow(ax, 2.30, 9.06, 2.30, 8.66, HUMAN)
    rounded_box(ax, 2.30, 8.32, 2.65, 0.66, "white", HUMAN, 1.0, 0.10)
    icon_answer(ax, 1.49, 8.32, 0.36, HUMAN)
    multiline_text(ax, 2.68, 8.32, "Model-Knowledge Answer\nvia Streaming UI", 7.4, INK, "bold")

    arrow(ax, 7.10, 9.06, 7.10, 8.66, ASSIST)
    hex_box(ax, 7.10, 8.32, 3.10, 0.70, "white", ASSIST)
    icon_plan(ax, 6.15, 8.32, 0.37, ASSIST)
    multiline_text(ax, 7.50, 8.32, "Structured Task Planning", 7.9, INK, "bold")
    arrow(ax, 7.10, 7.97, 7.10, 7.60, ASSIST)
    rounded_box(ax, 7.10, 7.20, 3.60, 0.78, "white", ASSIST, 1.1, 0.10)
    icon_cards(ax, 5.92, 7.20, 0.36, ASSIST, "check")
    multiline_text(ax, 7.55, 7.20, "Canonical Intent Compilation\nand Semantic Validation", 7.6, INK, "bold")
    arrow(ax, 7.10, 6.81, 7.10, 6.47, ASSIST)
    diamond(ax, 7.10, 6.08, 3.15, 0.78, "white", ASSIST)
    icon_shield(ax, 6.12, 6.08, 0.35, ASSIST)
    multiline_text(ax, 7.48, 6.08, "Runtime Execution Gate", 7.8, INK, "bold")

    # Four tool families.
    tool_targets = [(1.50, 4.92), (3.83, 4.92), (6.17, 4.92), (8.50, 4.92)]
    branch_down(ax, (7.10, 5.69), tool_targets, 5.42, ASSIST)
    tool_specs = [
        ("Entity and Value\nResolution", icon_lookup),
        ("Row and Text\nRetrieval", icon_table),
        ("Aggregation and\nComparison", icon_sigma),
        ("Numeric Effect\nExtraction", icon_effect),
    ]
    for (x, y), (label, fn) in zip(tool_targets, tool_specs):
        rounded_box(ax, x, y, 2.05, 0.90, "white", ASSIST, 1.0, 0.10)
        fn(ax, x - 0.56, y, 0.34, ASSIST)
        multiline_text(ax, x + 0.24, y, label, 7.0, INK, "bold")
    merge_down(ax, [(x, 4.47) for x, _ in tool_targets], (5.00, 3.98), 4.22, ASSIST)

    # Read-only boundary.
    rounded_box(ax, 5.00, 3.62, 3.65, 0.72, "white", DATA, 1.2, 0.10)
    icon_database(ax, 3.85, 3.62, 0.40, DATA, True)
    multiline_text(ax, 5.45, 3.62, "Read-Only RNAi Database", 8.3, INK, "bold")
    rounded_box(ax, 8.35, 3.92, 2.25, 0.48, "white", GRAY, 0.8, 0.08, "--")
    multiline_text(
        ax,
        8.35,
        3.92,
        "Coverage may trigger an\nadditional retrieval round",
        6.4,
        MUTED,
        "normal",
    )

    arrow(ax, 5.00, 3.26, 5.00, 2.91, DATA)
    rounded_box(ax, 5.00, 2.57, 3.65, 0.66, "white", DATA, 1.0, 0.10)
    icon_cards(ax, 3.86, 2.57, 0.38, DATA)
    multiline_text(ax, 5.42, 2.57, "Evidence Item Assembly", 8.2, INK, "bold")
    arrow(ax, 5.00, 2.24, 5.00, 1.89, DATA)
    hex_box(ax, 5.00, 1.52, 3.90, 0.74, "white", DATA)
    icon_checklist(ax, 3.78, 1.52, 0.38, DATA)
    multiline_text(ax, 5.43, 1.52, "Requirement Coverage and Judge", 8.0, INK, "bold")
    arrow(ax, 5.00, 1.15, 5.00, 0.82, DATA)
    diamond(ax, 5.00, 0.42, 3.15, 0.78, "white", DATA)
    multiline_text(ax, 5.00, 0.42, "Accepted Answer Evidence?", 7.8, INK, "bold")
    branch_down(ax, (5.00, 0.03), [(2.85, -0.45), (7.15, -0.45)], -0.20, DATA)
    ax.set_ylim(-2.15, 14)
    rounded_box(ax, 2.85, -0.87, 3.45, 0.82, "white", ASSIST, 1.1, 0.10)
    icon_answer(ax, 1.78, -0.87, 0.40, ASSIST)
    multiline_text(ax, 3.25, -0.87, "Evidence-Grounded Composition\nand Claim Validation", 7.5, INK, "bold")
    rounded_box(ax, 7.15, -0.87, 3.25, 0.82, "white", WARN, 1.0, 0.10)
    icon_cards(ax, 6.14, -0.87, 0.37, WARN, "warning")
    multiline_text(ax, 7.58, -0.87, "Evidence Limitation\nResponse", 7.6, INK, "bold")
    multiline_text(ax, 3.65, -0.25, "Yes", 6.8, ASSIST)
    multiline_text(ax, 6.34, -0.25, "No", 6.8, WARN)
    merge_down(ax, [(2.85, -1.28), (7.15, -1.28)], (5.00, -1.73), -1.48, HUMAN)
    rounded_box(ax, 5.00, -1.93, 3.25, 0.62, "white", HUMAN, 1.0, 0.10)
    icon_chat(ax, 3.98, -1.93, 0.34, HUMAN)
    multiline_text(ax, 5.40, -1.93, "Streaming UI Response", 7.8, INK, "bold")

    ax.set_ylim(-2.45, 14)
    save(fig, "04_AI_Assistant_workflow")


def reader_data() -> tuple[np.ndarray, list[str]]:
    data = np.array(
        [
            [92.59, 96.67, 88.14, 100.00],
            [91.89, 97.44, 97.44, 100.00],
            [84.85, 86.67, 90.00, 91.43],
            [82.14, 81.82, 85.25, 93.55],
            [89.47, 87.18, 89.47, 95.00],
            [85.19, 93.75, 78.69, 98.36],
            [85.71, 90.91, 72.34, 90.91],
            [67.89, 83.64, 81.48, 90.32],
            [91.89, 92.31, 82.93, 90.00],
            [77.11, 95.83, 43.08, 82.88],
        ]
    )
    methods = ["Bare\nDeepSeek", "Reader +\nDeepSeek*", "Reader +\nQwen", "Reader +\nGPT-5.6"]
    return data, methods


def draw_reader_performance() -> None:
    data, methods = reader_data()
    bare = data[:, 0]
    colors = [GRAY, READER, DATA, ASSIST]
    markers = ["o", "o", "D", "s"]

    fig = plt.figure(figsize=(16, 9))
    fig.text(0.045, 0.955, "AI Reader performance across ten RNAi documents", fontsize=16, fontweight="bold", color=INK, va="top")
    fig.text(0.045, 0.918, "GPT-5.6 provides the strongest overall extraction; document-level effects remain heterogeneous.", fontsize=9.7, color=MUTED, va="top")

    # a — annotated heatmap
    axh = fig.add_axes([0.055, 0.53, 0.35, 0.33])
    cmap = LinearSegmentedColormap.from_list("reader_seq", ["#F6FAFA", "#B8DCDD", READER])
    im = axh.imshow(data, vmin=40, vmax=100, cmap=cmap, aspect="auto")
    axh.set_xticks(np.arange(4), methods)
    axh.set_yticks(np.arange(10), [f"Paper {i}" for i in range(1, 11)])
    axh.tick_params(length=0)
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            val = data[i, j]
            axh.text(j, i, f"{val:.1f}", ha="center", va="center", fontsize=7.2, color="white" if val > 86 else INK)
    for spine in axh.spines.values():
        spine.set_visible(False)
    cax = fig.add_axes([0.414, 0.55, 0.010, 0.27])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("Document-level F1 (%)", fontsize=8, color=TEXT)
    cb.ax.tick_params(labelsize=7, colors=TEXT, length=2)
    cb.outline.set_linewidth(0.6)
    axh.set_title("Exact document-level F1 values", loc="left", pad=9, color=INK)
    add_panel_letter(axh, "a")

    # b — parity small multiples
    parity_positions = [
        [0.49, 0.58, 0.15, 0.25],
        [0.66, 0.58, 0.15, 0.25],
        [0.83, 0.58, 0.15, 0.25],
    ]
    pnames = ["Reader + DeepSeek*", "Reader + Qwen", "Reader + GPT-5.6"]
    for k, (pos, name) in enumerate(zip(parity_positions, pnames), start=1):
        ax = fig.add_axes(pos)
        ax.plot([40, 102], [40, 102], color=GRID, lw=1.0, zorder=0)
        face = "none" if k == 1 else colors[k]
        ax.scatter(bare, data[:, k], s=26, facecolors=face, edgecolors=colors[k], marker=markers[k], linewidths=1.0, zorder=2)
        for idx in [7, 9]:
            ax.annotate(f"P{idx+1}", (bare[idx], data[idx, k]), xytext=(3, 3), textcoords="offset points", fontsize=6.3, color=TEXT)
        ax.set_xlim(40, 102)
        ax.set_ylim(40, 102)
        ax.set_xticks([40, 60, 80, 100])
        ax.set_yticks([40, 60, 80, 100])
        if k == 1:
            ax.set_ylabel("AI Reader F1 (%)")
        else:
            ax.set_yticklabels([])
        ax.set_xlabel("Bare DeepSeek F1 (%)")
        ax.set_title(name, fontsize=8.3, color=INK, pad=6)
        clean_axis(ax)
        ax.set_aspect("equal", adjustable="box")
        if k == 1:
            add_panel_letter(ax, "b")
    fig.text(0.49, 0.86, "Per-document parity against Bare DeepSeek", fontsize=10, color=INK, va="bottom")

    # c — per-document difference plot
    axd = fig.add_axes([0.08, 0.12, 0.86, 0.31])
    y = np.arange(10)
    offsets = [-0.18, 0.0, 0.18]
    for k, off in zip([1, 2, 3], offsets):
        delta = data[:, k] - bare
        face = "none" if k == 1 else colors[k]
        axd.scatter(delta, y + off, s=34, marker=markers[k], facecolors=face, edgecolors=colors[k], linewidths=1.15, label=pnames[k - 1], zorder=3)
    axd.axvline(0, color=INK, lw=0.9)
    axd.set_yticks(y, [f"Paper {i}" for i in range(1, 11)])
    axd.invert_yaxis()
    axd.set_xlim(-38, 26)
    axd.set_xticks(np.arange(-30, 21, 10))
    axd.grid(axis="x", color=GRID, lw=0.65)
    axd.set_xlabel("Change in document-level F1 relative to Bare DeepSeek (percentage points)")
    axd.set_title("Tool-chain effects vary across documents", loc="left", pad=8, color=INK)
    clean_axis(axd)
    axd.legend(
        loc="upper right",
        bbox_to_anchor=(1.0, 1.14),
        frameon=False,
        ncol=3,
        fontsize=7.6,
        handletextpad=0.4,
        columnspacing=1.2,
    )
    add_panel_letter(axd, "c")
    fig.text(0.08, 0.055, "* Reference-only configuration: seven documents were newly run; Papers 1, 3, and 7 use historical results. Independent GPT-5.4 review covers 8/10 documents, and the Gold total differs slightly.", fontsize=7.1, color=MUTED)
    fig.text(0.08, 0.030, "Bare DeepSeek uses plain PDF text with a compact prompt and no AI Reader extraction pipeline. Higher F1 is better.", fontsize=7.1, color=MUTED)

    save(fig, "02_AI_Reader_performance")


def draw_reader_table() -> None:
    rows = [
        ["Bare DeepSeek", "91.4", "75.1", "82.4", "84.9", "244 / 23 / 81", "2", "10 / 10"],
        ["AI Reader + DeepSeek*", "89.8", "90.9", "90.3", "90.6", "290 / 33 / 29", "13", "8 / 10"],
        ["AI Reader + Qwen", "86.6", "72.4", "78.9", "80.9", "239 / 37 / 91", "17", "10 / 10"],
        ["AI Reader + GPT-5.6", "93.3", "90.7", "92.0", "93.3", "294 / 21 / 30", "8", "10 / 10"],
    ]
    headers = ["Method", "Micro P\n(%)", "Micro R\n(%)", "Micro F1\n(%)", "Macro F1\n(%)", "TP / FP / FN", "Owner\nmisbinding", "Review coverage\n(documents)"]
    fig = plt.figure(figsize=(15, 5.7))
    ax = fig.add_axes([0.04, 0.08, 0.92, 0.84])
    ax.axis("off")
    ax.text(0.0, 1.04, "AI Reader performance summary", transform=ax.transAxes, fontsize=14, color="black", fontweight="bold", ha="left", va="bottom", clip_on=False)
    ax.text(0.0, 0.985, "Ten-document V4-R2 benchmark", transform=ax.transAxes, fontsize=8.8, color="#333333", ha="left", va="top", clip_on=False)

    table = ax.table(cellText=rows, colLabels=headers, cellLoc="center", colLoc="center", bbox=[0.0, 0.27, 1.0, 0.62], colWidths=[0.23, 0.09, 0.09, 0.09, 0.09, 0.15, 0.11, 0.15])
    table.auto_set_font_size(False)
    table.set_fontsize(8.6)
    for (r, c), cell in table.get_celld().items():
        cell.set_facecolor("white")
        cell.set_edgecolor("white")
        cell.set_linewidth(0)
        cell.get_text().set_color("black")
        cell.get_text().set_fontfamily(FONT)
        if r == 0:
            cell.get_text().set_fontweight("bold")
        if c == 0:
            cell.get_text().set_ha("left")
    # Emphasize best values using weight only.
    for rc in [(4, 1), (4, 2), (4, 3), (4, 4)]:
        table[rc].get_text().set_fontweight("bold")

    # Pure black booktabs rules.
    ax.plot([0, 1], [0.90, 0.90], color="black", lw=1.6, transform=ax.transAxes, clip_on=False)
    ax.plot([0, 1], [0.765, 0.765], color="black", lw=0.8, transform=ax.transAxes, clip_on=False)
    ax.plot([0, 1], [0.27, 0.27], color="black", lw=1.6, transform=ax.transAxes, clip_on=False)
    ax.text(0.0, 0.19, "* Reference-only result: seven documents were newly run; Papers 1, 3, and 7 use historical results; independent GPT-5.4 review covers 8/10 documents.", transform=ax.transAxes, fontsize=7.3, color="black", ha="left", va="top")
    ax.text(0.0, 0.12, "The Gold total differs slightly from the other configurations; the row should not be interpreted as a strictly paired ten-document experiment.", transform=ax.transAxes, fontsize=7.3, color="black", ha="left", va="top")
    ax.text(0.0, 0.05, "P, precision; R, recall. Percentages are rounded to one decimal place. Bold indicates the best value within a comparable column.", transform=ax.transAxes, fontsize=7.3, color="black", ha="left", va="top")
    save(fig, "03_AI_Reader_performance_table")


def assistant_metrics():
    cats = [
        "Overall",
        "Aggregate",
        "Concept",
        "Cross-table",
        "Normalization",
        "Out-of-scope",
        "Simple multitask",
        "Single entity",
        "Single field",
    ]
    n = [40, 4, 4, 4, 8, 4, 4, 6, 6]
    direct_full = np.array([65.0, 100, 100, 75, 75, 100, 50, 33.333, 16.667])
    v16_full = np.array([75.0, 100, 100, 50, 50, 75, 50, 83.333, 100])
    direct_recall = np.array([88.333, 100, 100, 91.667, 91.667, 100, 83.333, 77.778, 72.222])
    v16_recall = np.array([84.167, 100, 100, 66.667, 66.667, 91.667, 66.667, 88.889, 100])
    return cats, n, direct_full, v16_full, direct_recall, v16_recall


def draw_assistant_performance() -> None:
    cats, ns, df, vf, dr, vr = assistant_metrics()
    fig = plt.figure(figsize=(16, 9))
    fig.text(0.045, 0.955, "AI Assistant deterministic task-coverage diagnostics", fontsize=16, fontweight="bold", color=INK, va="top")
    fig.text(0.045, 0.918, "V16 improves full task coverage in entity-focused queries, while component coverage decreases in several complex categories.", fontsize=9.7, color=MUTED, va="top")

    # a — paired 2x2 transition matrix
    axm = fig.add_axes([0.065, 0.50, 0.31, 0.34])
    matrix = np.array([[4, 6], [10, 20]])  # rows: V16 partial/full; cols: Direct partial/full
    cmap = LinearSegmentedColormap.from_list("assist_seq", ["#F6F8FA", "#A9C3DD", ASSIST])
    axm.imshow(matrix, vmin=0, vmax=20, cmap=cmap, aspect="equal")
    axm.set_xticks([0, 1], ["Partially covered", "Fully covered"])
    axm.set_yticks([0, 1], ["Partially covered", "Fully covered"])
    axm.set_xlabel("Direct SQL classification")
    axm.set_ylabel("AI Assistant V16 classification")
    axm.tick_params(length=0)
    for i in range(2):
        for j in range(2):
            v = matrix[i, j]
            axm.text(j, i, str(v), ha="center", va="center", fontsize=15, fontweight="bold", color="white" if v >= 10 else INK)
    for spine in axm.spines.values():
        spine.set_visible(False)
    axm.set_title("Ten cases are upgraded and six are downgraded", loc="left", pad=9, color=INK)
    add_panel_letter(axm, "a")
    fig.text(0.069, 0.445, "Each cell reports paired case counts (n = 40).", fontsize=7.2, color=MUTED)

    # b — category-level difference plots, separated by metric level.
    full_delta = vf - df
    recall_delta = vr - dr
    yy = np.arange(len(cats))
    fig.text(0.46, 0.86, "Category-level changes concentrate in entity and field retrieval", fontsize=10, color=INK, va="bottom")
    axf = fig.add_axes([0.46, 0.49, 0.235, 0.34])
    axc = fig.add_axes([0.72, 0.49, 0.235, 0.34])
    for ax, delta, title, color, marker, filled in [
        (axf, full_delta, "Fully covered tasks", ASSIST, "o", True),
        (axc, recall_delta, "Component recall", DATA, "s", False),
    ]:
        ax.axvline(0, color=INK, lw=0.9)
        if filled:
            ax.scatter(delta, yy, s=38, color=color, edgecolor="white", linewidth=0.6, zorder=3)
        else:
            ax.scatter(delta, yy, s=38, marker=marker, facecolor="white", edgecolor=color, linewidth=1.2, zorder=3)
        ax.set_yticks(yy)
        ax.invert_yaxis()
        ax.set_xlim(-34, 90)
        ax.set_xticks(np.arange(-20, 81, 20))
        ax.grid(axis="x", color=GRID, lw=0.65)
        ax.set_title(title, loc="left", pad=7, color=INK, fontsize=8.8)
        clean_axis(ax)
    axf.set_yticklabels([f"{c}  (n={n})" for c, n in zip(cats, ns)])
    axc.set_yticklabels([])
    axf.set_xlabel("V16 − Direct SQL (percentage points)")
    axc.set_xlabel("V16 − Direct SQL (percentage points)")
    add_panel_letter(axf, "b")

    # c — raw paired component-recall changes
    axr = fig.add_axes([0.09, 0.12, 0.82, 0.23])
    deltas = np.array([-2 / 3] * 5 + [-1 / 3] * 5 + [0] * 20 + [1 / 3] * 10) * 100
    rng = np.random.default_rng(20260730)
    jitter = rng.uniform(-0.12, 0.12, len(deltas))
    axr.scatter(deltas, jitter, s=27, facecolor=ASSIST_LIGHT, edgecolor=ASSIST, linewidth=0.85)
    axr.axvline(0, color=INK, lw=0.9)
    axr.axhline(0, color=GRID, lw=0.6)
    axr.set_xlim(-75, 43)
    axr.set_ylim(-0.25, 0.25)
    axr.set_yticks([])
    axr.set_xticks([-66.7, -33.3, 0, 33.3], ["−66.7", "−33.3", "0", "+33.3"])
    axr.set_xlabel("Per-case component recall: V16 − Direct SQL (percentage points)")
    axr.set_title("Component recall improves in 10 cases, is unchanged in 20, and decreases in 10", loc="left", pad=8, color=INK)
    clean_axis(axr)
    axr.spines["left"].set_visible(False)
    add_panel_letter(axr, "c")
    fig.text(0.09, 0.055, "Metrics are deterministic task-coverage proxies based on response, task-path, and evidence components. They are not semantic accuracy or row-level database recall.", fontsize=7.3, color=MUTED)
    fig.text(0.09, 0.030, "No semantic gold standard or independent GPT judge was used. Fixed evaluation set: n = 40 cases.", fontsize=7.3, color=MUTED)
    save(fig, "05_AI_Assistant_performance")


def draw_assistant_table() -> None:
    cats, ns, df, vf, dr, vr = assistant_metrics()
    direct_counts = [26, 4, 4, 3, 6, 4, 2, 2, 1]
    v16_counts = [30, 4, 4, 2, 4, 3, 2, 5, 6]
    rows = []
    for i, cat in enumerate(cats):
        rows.append(
            [
                cat,
                str(ns[i]),
                f"{direct_counts[i]}/{ns[i]} ({df[i]:.1f}%)",
                f"{v16_counts[i]}/{ns[i]} ({vf[i]:.1f}%)",
                f"{dr[i]:.1f}%",
                f"{vr[i]:.1f}%",
            ]
        )
    headers = ["Task category", "n", "Direct SQL\nfully covered", "AI Assistant V16\nfully covered", "Direct SQL\ncomponent recall", "AI Assistant V16\ncomponent recall"]

    fig = plt.figure(figsize=(15, 7.4))
    ax = fig.add_axes([0.04, 0.07, 0.92, 0.87])
    ax.axis("off")
    ax.text(0.0, 1.03, "AI Assistant deterministic task-coverage summary", transform=ax.transAxes, fontsize=14, color="black", fontweight="bold", ha="left", va="bottom", clip_on=False)
    ax.text(0.0, 0.98, "Fixed evaluation set, n = 40", transform=ax.transAxes, fontsize=8.8, color="#333333", ha="left", va="top", clip_on=False)
    table = ax.table(cellText=rows, colLabels=headers, cellLoc="center", colLoc="center", bbox=[0.0, 0.22, 1.0, 0.70], colWidths=[0.22, 0.06, 0.18, 0.20, 0.17, 0.17])
    table.auto_set_font_size(False)
    table.set_fontsize(8.2)
    for (r, c), cell in table.get_celld().items():
        cell.set_facecolor("white")
        cell.set_edgecolor("white")
        cell.set_linewidth(0)
        cell.get_text().set_color("black")
        cell.get_text().set_fontfamily(FONT)
        if r == 0 or r == 1:
            cell.get_text().set_fontweight("bold")
        if c == 0:
            cell.get_text().set_ha("left")
    ax.plot([0, 1], [0.92, 0.92], color="black", lw=1.6, transform=ax.transAxes, clip_on=False)
    ax.plot([0, 1], [0.842, 0.842], color="black", lw=0.8, transform=ax.transAxes, clip_on=False)
    ax.plot([0, 1], [0.22, 0.22], color="black", lw=1.6, transform=ax.transAxes, clip_on=False)
    ax.text(0.0, 0.15, "Fully covered and partially covered are deterministic task-coverage proxies, not semantic correctness labels.", transform=ax.transAxes, fontsize=7.3, color="black", ha="left", va="top")
    ax.text(0.0, 0.09, "Component recall is the mean fraction of three observable components present per case: non-error response, appropriate task path, and evidence.", transform=ax.transAxes, fontsize=7.3, color="black", ha="left", va="top")
    ax.text(0.0, 0.03, "No semantic gold standard or independent GPT judge was used. Percentages are rounded to one decimal place.", transform=ax.transAxes, fontsize=7.3, color="black", ha="left", va="top")
    save(fig, "06_AI_Assistant_performance_table")


def main() -> None:
    configure_rc()
    draw_reader_workflow()
    draw_reader_performance()
    draw_reader_table()
    draw_assistant_workflow()
    draw_assistant_performance()
    draw_assistant_table()
    print(f"Generated SVG files in {OUT}")


if __name__ == "__main__":
    main()
