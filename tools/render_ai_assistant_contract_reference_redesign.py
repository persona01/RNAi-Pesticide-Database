from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import (
    Circle,
    FancyArrowPatch,
    FancyBboxPatch,
    PathPatch,
    Polygon,
    Rectangle,
)
from matplotlib.path import Path as MplPath


# Nature-style vector export: editable text, restrained typography, thin linework.
mpl.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans", "sans-serif"],
        "font.size": 7.0,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "axes.linewidth": 0.9,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
    }
)


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "work_report_assets_20260730" / "reference_paper_redesign"
SVG_PATH = OUT_DIR / "07_AI_Assistant_unified_contract_python_vector.svg"
PNG_PATH = OUT_DIR / "_preview" / "07_AI_Assistant_unified_contract_python_vector.png"
PDF_PATH = OUT_DIR / "_preview" / "07_AI_Assistant_unified_contract_python_vector.pdf"
TIFF_PATH = OUT_DIR / "_preview" / "07_AI_Assistant_unified_contract_python_vector.tiff"


INK = "#1D292E"
TEXT = "#334147"
MUTED = "#68767A"
LINE = "#7A8687"
HAIR = "#B9C2C1"
FIELD = "#F3F6F6"
WHITE = "#FFFFFF"

TEAL = "#157F86"
TEAL_LIGHT = "#DDEFF0"
AMBER = "#C88B22"
AMBER_LIGHT = "#F7ECD3"
BLUE = "#1686B1"
BLUE_DARK = "#226C8D"
BLUE_LIGHT = "#DCEEF5"
PLUM = "#9B4B78"
PLUM_LIGHT = "#F1E3EB"
VIOLET = "#665890"
VIOLET_LIGHT = "#E9E6F1"
GREEN = "#4B8762"
GREEN_LIGHT = "#E2EFE6"
RUST = "#A95249"
RUST_LIGHT = "#F2E2DF"


def add_text(
    ax,
    x: float,
    y: float,
    value: str,
    size: float = 8.0,
    color: str = TEXT,
    weight: str = "normal",
    ha: str = "left",
    va: str = "center",
    family: str | None = None,
    linespacing: float = 1.12,
    zorder: int = 10,
):
    return ax.text(
        x,
        y,
        value,
        fontsize=size,
        color=color,
        fontweight=weight,
        ha=ha,
        va=va,
        family=family,
        linespacing=linespacing,
        zorder=zorder,
    )


def rounded_box(ax, xy, width, height, face, edge, radius=0.08, lw=1.2, zorder=2):
    patch = FancyBboxPatch(
        xy,
        width,
        height,
        boxstyle=f"round,pad=0.02,rounding_size={radius}",
        facecolor=face,
        edgecolor=edge,
        linewidth=lw,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def arrow(ax, start, end, color=LINE, lw=1.25, scale=9, zorder=3):
    patch = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=scale,
        linewidth=lw,
        color=color,
        shrinkA=0,
        shrinkB=0,
        joinstyle="miter",
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def segment(ax, start, end, color=LINE, lw=1.15, zorder=2, ls="-"):
    ax.plot(
        [start[0], end[0]],
        [start[1], end[1]],
        color=color,
        linewidth=lw,
        linestyle=ls,
        solid_capstyle="round",
        zorder=zorder,
    )


def bracket_label(ax, x0, x1, y, label, color=MUTED):
    segment(ax, (x0, y), (x1, y), color=color, lw=0.85)
    segment(ax, (x0, y), (x0, y - 0.11), color=color, lw=0.85)
    segment(ax, (x1, y), (x1, y - 0.11), color=color, lw=0.85)
    add_text(ax, (x0 + x1) / 2, y + 0.10, label, 7.1, color, ha="center")


def speech_bubble(ax, cx, cy):
    rounded_box(ax, (cx - 0.47, cy - 0.34), 0.94, 0.68, WHITE, TEAL, 0.18, 1.45, 5)
    tail = Polygon(
        [(cx - 0.20, cy - 0.32), (cx - 0.10, cy - 0.53), (cx + 0.02, cy - 0.31)],
        closed=True,
        facecolor=WHITE,
        edgecolor=TEAL,
        linewidth=1.25,
        zorder=5,
    )
    ax.add_patch(tail)
    for yy, width in [(cy + 0.13, 0.52), (cy - 0.02, 0.63), (cy - 0.17, 0.38)]:
        segment(ax, (cx - 0.28, yy), (cx - 0.28 + width, yy), color=TEAL, lw=1.15, zorder=6)


def planner_document(ax, cx, cy):
    # A split document: the Y-shaped interior is a visual statement of task decomposition.
    rounded_box(ax, (cx - 0.43, cy - 0.47), 0.86, 0.94, WHITE, TEAL, 0.07, 1.45, 5)
    ax.add_patch(Rectangle((cx - 0.43, cy + 0.27), 0.86, 0.20, facecolor=TEAL_LIGHT, edgecolor="none", zorder=5))
    add_text(ax, cx, cy + 0.36, "PLAN", 7.0, TEAL, "bold", ha="center", zorder=7)
    segment(ax, (cx, cy + 0.18), (cx, cy - 0.02), TEAL, 1.25, 6)
    segment(ax, (cx, cy - 0.02), (cx - 0.23, cy - 0.24), TEAL, 1.25, 6)
    segment(ax, (cx, cy - 0.02), (cx + 0.23, cy - 0.24), TEAL, 1.25, 6)
    for xx in (cx - 0.23, cx + 0.23):
        ax.add_patch(Circle((xx, cy - 0.30), 0.06, facecolor=TEAL, edgecolor=WHITE, linewidth=0.8, zorder=7))


def executable_hex(ax, cx, cy):
    w, h, cut = 1.05, 0.82, 0.18
    pts = [
        (cx - w / 2 + cut, cy - h / 2),
        (cx + w / 2 - cut, cy - h / 2),
        (cx + w / 2, cy),
        (cx + w / 2 - cut, cy + h / 2),
        (cx - w / 2 + cut, cy + h / 2),
        (cx - w / 2, cy),
    ]
    ax.add_patch(Polygon(pts, closed=True, facecolor=AMBER_LIGHT, edgecolor=AMBER, linewidth=1.45, zorder=5))
    add_text(ax, cx - 0.16, cy, "{", 17, AMBER, "bold", ha="center", zorder=7)
    add_text(ax, cx + 0.16, cy, "}", 17, AMBER, "bold", ha="center", zorder=7)
    ax.add_patch(Circle((cx, cy), 0.055, facecolor=AMBER, edgecolor="none", zorder=7))


def runtime_gate(ax, cx, cy):
    # A checkpoint aperture rather than a shield: the gate evaluates runtime state only.
    ax.add_patch(Rectangle((cx - 0.29, cy - 0.45), 0.58, 0.90, facecolor=WHITE, edgecolor=AMBER, linewidth=1.4, zorder=5))
    ax.add_patch(Rectangle((cx - 0.21, cy - 0.31), 0.12, 0.62, facecolor=AMBER_LIGHT, edgecolor=AMBER, linewidth=0.85, zorder=6))
    ax.add_patch(Rectangle((cx + 0.09, cy - 0.31), 0.12, 0.62, facecolor=AMBER_LIGHT, edgecolor=AMBER, linewidth=0.85, zorder=6))
    ax.add_patch(Circle((cx, cy + 0.19), 0.055, facecolor=GREEN, edgecolor="none", zorder=7))
    ax.add_patch(Circle((cx, cy - 0.02), 0.055, facecolor=AMBER, edgecolor="none", zorder=7))
    ax.add_patch(Circle((cx, cy - 0.23), 0.055, facecolor=RUST, edgecolor="none", zorder=7))


def target_icon(ax, cx, cy):
    ax.add_patch(Circle((cx, cy), 0.15, facecolor=WHITE, edgecolor=TEAL, linewidth=1.1, zorder=7))
    ax.add_patch(Circle((cx, cy), 0.055, facecolor=TEAL, edgecolor="none", zorder=8))
    segment(ax, (cx - 0.22, cy), (cx + 0.22, cy), TEAL, 0.9, 8)
    segment(ax, (cx, cy - 0.22), (cx, cy + 0.22), TEAL, 0.9, 8)


def table_text_icon(ax, cx, cy):
    ax.add_patch(Rectangle((cx - 0.21, cy - 0.17), 0.42, 0.34, facecolor=WHITE, edgecolor=BLUE_DARK, linewidth=1.0, zorder=7))
    segment(ax, (cx - 0.21, cy + 0.04), (cx + 0.21, cy + 0.04), BLUE_DARK, 0.8, 8)
    segment(ax, (cx - 0.07, cy - 0.17), (cx - 0.07, cy + 0.17), BLUE_DARK, 0.8, 8)
    segment(ax, (cx + 0.08, cy - 0.17), (cx + 0.08, cy + 0.17), BLUE_DARK, 0.8, 8)


def bars_icon(ax, cx, cy):
    for dx, hh in [(-0.16, 0.14), (-0.02, 0.25), (0.12, 0.36)]:
        ax.add_patch(Rectangle((cx + dx, cy - 0.18), 0.09, hh, facecolor=BLUE, edgecolor="none", zorder=8))
    segment(ax, (cx - 0.21, cy - 0.19), (cx + 0.24, cy - 0.19), BLUE_DARK, 0.9, 8)


def effect_icon(ax, cx, cy):
    segment(ax, (cx - 0.22, cy - 0.18), (cx - 0.22, cy + 0.19), PLUM, 0.85, 8)
    segment(ax, (cx - 0.22, cy - 0.18), (cx + 0.23, cy - 0.18), PLUM, 0.85, 8)
    xs = [cx - 0.18, cx - 0.08, cx + 0.02, cx + 0.12, cx + 0.21]
    ys = [cy - 0.11, cy - 0.03, cy + 0.08, cy + 0.13, cy + 0.16]
    ax.plot(xs, ys, color=PLUM, linewidth=1.25, marker="o", markersize=2.2, zorder=9)


def tool_lane(ax, x, y, label, icon, accent):
    # Each family carries its own icon; hue is only a secondary cue.
    rounded_box(ax, (x, y - 0.24), 1.46, 0.48, WHITE, HAIR, 0.10, 0.95, 5)
    ax.add_patch(Rectangle((x, y - 0.24), 0.07, 0.48, facecolor=accent, edgecolor="none", zorder=6))
    icon(ax, x + 0.33, y)
    add_text(ax, x + 0.59, y, label, 7.4, TEXT, "bold", zorder=8)


def evidence_ledger(ax, x, y):
    # Stacked sheet edges plus a bound spine make immutability legible without relying on a lock icon.
    rounded_box(ax, (x + 0.09, y - 0.07), 1.20, 1.34, BLUE_LIGHT, BLUE_DARK, 0.08, 0.8, 4)
    rounded_box(ax, (x, y), 1.20, 1.34, WHITE, BLUE, 0.08, 1.55, 6)
    ax.add_patch(Rectangle((x, y), 0.16, 1.34, facecolor=BLUE_LIGHT, edgecolor="none", zorder=7))
    for yy in [y + 0.24, y + 0.51, y + 0.78, y + 1.05]:
        ax.add_patch(Circle((x + 0.08, yy), 0.035, facecolor=BLUE, edgecolor="none", zorder=8))
    add_text(ax, x + 0.25, y + 1.13, "EVIDENCE", 7.0, BLUE_DARK, "bold", zorder=8)
    rows = [
        ("content", GREEN, "●"),
        ("empty", MUTED, "○"),
        ("rejected", RUST, "■"),
        ("failed", VIOLET, "×"),
    ]
    for i, (label, color, glyph) in enumerate(rows):
        yy = y + 0.88 - 0.21 * i
        add_text(ax, x + 0.27, yy, glyph, 7.4, color, "bold", zorder=8)
        add_text(ax, x + 0.43, yy, label, 6.9, TEXT, zorder=8)
    add_text(ax, x + 0.60, y + 0.10, "frozen", 6.3, BLUE_DARK, "bold", ha="center", zorder=8)


def coverage_matrix(ax, x, y):
    rounded_box(ax, (x, y), 1.08, 1.04, WHITE, VIOLET, 0.08, 1.35, 5)
    add_text(ax, x + 0.54, y + 0.87, "COVERAGE", 6.8, VIOLET, "bold", ha="center", zorder=7)
    for i in range(3):
        for j in range(4):
            xx = x + 0.18 + j * 0.18
            yy = y + 0.19 + i * 0.18
            face = GREEN_LIGHT if (i + j) % 3 else VIOLET_LIGHT
            edge = GREEN if (i + j) % 3 else VIOLET
            ax.add_patch(Rectangle((xx, yy), 0.12, 0.12, facecolor=face, edgecolor=edge, linewidth=0.7, zorder=7))
    add_text(ax, x + 0.91, y + 0.28, "?", 7.2, RUST, "bold", ha="center", zorder=8)


def evidence_projection(ax, x, y):
    # EvidenceUse is a tag (usage decision); FactAtom is a linked unit (citable fact).
    tag = Polygon(
        [(x, y + 0.66), (x + 0.17, y + 0.84), (x + 1.04, y + 0.84), (x + 1.04, y + 0.48), (x + 0.17, y + 0.48)],
        closed=True,
        facecolor=VIOLET_LIGHT,
        edgecolor=VIOLET,
        linewidth=1.15,
        zorder=5,
    )
    ax.add_patch(tag)
    ax.add_patch(Circle((x + 0.17, y + 0.66), 0.035, facecolor=WHITE, edgecolor=VIOLET, linewidth=0.7, zorder=7))
    add_text(ax, x + 0.59, y + 0.66, "EvidenceUse", 7.1, VIOLET, "bold", ha="center", zorder=7)
    segment(ax, (x + 0.18, y + 0.23), (x + 0.86, y + 0.23), BLUE_DARK, 0.9, 5)
    for i, xx in enumerate([x + 0.22, x + 0.54, x + 0.86]):
        ax.add_patch(Circle((xx, y + 0.23), 0.105, facecolor=WHITE, edgecolor=BLUE, linewidth=1.1, zorder=7))
        add_text(ax, xx, y + 0.23, str(i + 1), 6.2, BLUE_DARK, "bold", ha="center", zorder=8)
    add_text(ax, x + 0.54, y - 0.02, "FactAtom", 7.1, BLUE_DARK, "bold", ha="center", zorder=7)


def answer_packet(ax, x, y):
    # A tabbed dossier: the only factual bundle visible to Composer.
    verts = [
        (x, y),
        (x + 1.28, y),
        (x + 1.28, y + 1.28),
        (x + 0.62, y + 1.28),
        (x + 0.49, y + 1.43),
        (x, y + 1.43),
        (x, y),
    ]
    codes = [MplPath.MOVETO] + [MplPath.LINETO] * 5 + [MplPath.CLOSEPOLY]
    ax.add_patch(PathPatch(MplPath(verts, codes), facecolor=PLUM_LIGHT, edgecolor=PLUM, linewidth=1.55, zorder=5))
    add_text(ax, x + 0.17, y + 1.18, "ANSWER\nPACKET v3", 6.4, PLUM, "bold", linespacing=0.90, zorder=7)
    labels = [("question", TEAL), ("uses", VIOLET), ("facts", BLUE), ("limits", RUST)]
    for i, (label, color) in enumerate(labels):
        yy = y + 0.93 - i * 0.21
        ax.add_patch(Rectangle((x + 0.17, yy - 0.055), 0.15, 0.11, facecolor=color, edgecolor="none", zorder=7))
        add_text(ax, x + 0.39, yy, label, 6.7, TEXT, zorder=7)


def composer_icon(ax, x, y):
    pts = [(x, y + 0.20), (x + 0.18, y + 1.12), (x + 0.86, y + 1.12), (x + 1.04, y + 0.20), (x + 0.52, y)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=WHITE, edgecolor=PLUM, linewidth=1.35, zorder=5))
    for i, width in enumerate([0.43, 0.56, 0.36]):
        yy = y + 0.79 - i * 0.20
        segment(ax, (x + 0.27, yy), (x + 0.27 + width, yy), PLUM, 1.0, 7)


def response_page(ax, x, y):
    rounded_box(ax, (x, y), 1.25, 1.42, WHITE, PLUM, 0.08, 1.5, 5)
    ax.add_patch(Rectangle((x, y + 1.17), 1.25, 0.25, facecolor=PLUM_LIGHT, edgecolor="none", zorder=6))
    add_text(ax, x + 0.62, y + 1.295, "ANSWER", 7.0, PLUM, "bold", ha="center", zorder=8)
    for i, width in enumerate([0.83, 0.96, 0.69, 0.88]):
        yy = y + 0.98 - i * 0.20
        segment(ax, (x + 0.17, yy), (x + 0.17 + width, yy), TEXT, 0.9, 7)
    add_text(ax, x + 0.94, y + 0.78, "[E3]", 5.9, BLUE_DARK, "bold", ha="center", zorder=8)
    ax.add_patch(Rectangle((x + 0.15, y + 0.11), 0.95, 0.18, facecolor=BLUE_LIGHT, edgecolor="none", zorder=6))
    add_text(ax, x + 0.62, y + 0.20, "sources + data", 6.2, BLUE_DARK, "bold", ha="center", zorder=8)


def planner_schema(ax):
    x, y, w, h = 0.55, 0.43, 2.95, 2.60
    # Folded paper silhouette.
    pts = [(x, y), (x + w, y), (x + w, y + h - 0.28), (x + w - 0.28, y + h), (x, y + h)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=WHITE, edgecolor=TEAL, linewidth=1.45, zorder=3))
    segment(ax, (x + w - 0.28, y + h), (x + w - 0.28, y + h - 0.28), TEAL, 0.9, 4)
    segment(ax, (x + w - 0.28, y + h - 0.28), (x + w, y + h - 0.28), TEAL, 0.9, 4)
    add_text(ax, x + 0.18, y + h - 0.25, "PlannerOutput", 9.2, TEAL, "bold")
    add_text(ax, x + 0.18, y + h - 0.55, "tasks: Task[]", 6.8, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 0.77, "tool_intents: ToolIntent[]", 6.8, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 1.07, "Task", 7.5, TEAL, "bold")
    add_text(ax, x + 0.18, y + h - 1.29, "id · question · goal · depends_on[]", 6.3, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 1.50, "requirements:", 6.3, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.35, y + h - 1.70, "TaskRequirementContract v4", 6.3, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 1.98, "AnswerRequirement", 7.4, TEAL, "bold")
    add_text(ax, x + 0.18, y + h - 2.18, "kind · field_concepts[] · field_domains[]", 5.95, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 2.38, "scope(s)[] · source_sets[] · source_clause", 5.85, TEXT, family="DejaVu Sans Mono")


def executable_schema(ax):
    x, y, w, h, c = 3.73, 0.52, 3.06, 2.48, 0.18
    pts = [
        (x + c, y), (x + w - c, y), (x + w, y + c), (x + w, y + h - c),
        (x + w - c, y + h), (x + c, y + h), (x, y + h - c), (x, y + c),
    ]
    ax.add_patch(Polygon(pts, closed=True, facecolor=WHITE, edgecolor=AMBER, linewidth=1.45, zorder=3))
    add_text(ax, x + 0.18, y + h - 0.24, "ExecutableIntent v3", 9.2, AMBER, "bold")
    add_text(ax, x + 0.18, y + h - 0.53, "call: ToolCall", 6.65, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.35, y + h - 0.73, "id · task_id · tool · params", 6.25, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 0.98, "provenance: SemanticProvenance v1", 6.45, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.35, y + h - 1.18, "operation · requested_concepts/domains[]", 5.85, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.35, y + h - 1.38, "resolved_fields[] · effective_scope(s)[]", 5.75, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.35, y + h - 1.58, "table_group", 6.15, TEXT, family="DejaVu Sans Mono")
    segment(ax, (x + 0.18, y + 0.68), (x + w - 0.18, y + 0.68), HAIR, 0.75, 4)
    add_text(ax, x + 0.18, y + 0.52, "GateResult", 7.4, AMBER, "bold")
    add_text(ax, x + 0.18, y + 0.33, "allowed · decision · reason_code?", 5.95, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + 0.15, "offending_path · normalized_call?", 5.85, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + w - 0.18, y + 0.02, "runtime state only", 5.7, AMBER, "bold", ha="right", va="bottom")


def evidence_schema(ax):
    x, y, w, h = 7.12, 0.38, 3.77, 2.62
    # Ledger backplate and binding strip.
    rounded_box(ax, (x + 0.10, y - 0.05), w, h, BLUE_LIGHT, BLUE_DARK, 0.06, 0.8, 2)
    rounded_box(ax, (x, y), w, h, WHITE, BLUE, 0.06, 1.5, 3)
    ax.add_patch(Rectangle((x, y), 0.13, h, facecolor=BLUE_LIGHT, edgecolor="none", zorder=4))
    for yy in [y + 0.38, y + 0.86, y + 1.34, y + 1.82, y + 2.28]:
        ax.add_patch(Circle((x + 0.065, yy), 0.025, facecolor=BLUE, edgecolor="none", zorder=5))
    add_text(ax, x + 0.25, y + h - 0.24, "EvidenceItem — immutable execution record", 8.7, BLUE_DARK, "bold")
    add_text(ax, x + 0.25, y + h - 0.53, "id · round · origin · kind · evidence_role · status", 6.05, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.25, y + h - 0.75, "tool · source_params · summary · facts", 6.1, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.25, y + h - 0.97, "coverage.executed_tables[]", 6.1, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.25, y + h - 1.22, "lineage", 6.35, BLUE_DARK, "bold", family="DejaVu Sans Mono")
    add_text(ax, x + 0.42, y + h - 1.42, "task_id · tool_call_id", 6.0, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.42, y + h - 1.62, "source_evidence_ids[] · semantic_provenance?", 5.55, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.25, y + 0.76, "reason_code · elapsed_ms", 5.8, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.25, y + 0.555, "kind", 6.8, BLUE_DARK, "bold", family="DejaVu Sans Mono")
    chips = [
        ("content", GREEN_LIGHT, GREEN, 0.62),
        ("empty", FIELD, MUTED, 0.56),
        ("gate rejected", RUST_LIGHT, RUST, 0.84),
        ("tool error", VIOLET_LIGHT, VIOLET, 0.70),
    ]
    xx = x + 0.68
    for label, face, edge, width in chips:
        rounded_box(ax, (xx, y + 0.43), width, 0.25, face, edge, 0.10, 0.75, 4)
        add_text(ax, xx + width / 2, y + 0.555, label, 5.05, edge, "bold", ha="center", zorder=6)
        xx += width + 0.07
    add_text(ax, x + 0.25, y + 0.20, "Judge derives EvidenceUse; execution evidence is never rewritten.", 5.85, BLUE_DARK, "bold")


def answer_schema(ax):
    x, y, w, h = 11.22, 0.42, 5.15, 2.58
    # Folder silhouette with an asymmetric tab, mirroring the delivered packet rather than a generic card.
    verts = [
        (x, y), (x + w, y), (x + w, y + h), (x + 1.45, y + h),
        (x + 1.25, y + h + 0.16), (x, y + h + 0.16), (x, y),
    ]
    codes = [MplPath.MOVETO] + [MplPath.LINETO] * 5 + [MplPath.CLOSEPOLY]
    ax.add_patch(PathPatch(MplPath(verts, codes), facecolor=WHITE, edgecolor=PLUM, linewidth=1.5, zorder=3))
    sep1, sep2 = x + 1.55, x + 3.72
    segment(ax, (sep1, y + 0.18), (sep1, y + h - 0.16), HAIR, 0.75, 4)
    segment(ax, (sep2, y + 0.18), (sep2, y + h - 0.16), HAIR, 0.75, 4)

    add_text(ax, x + 0.18, y + h - 0.10, "JudgeOutput", 8.4, VIOLET, "bold")
    add_text(ax, x + 0.18, y + h - 0.42, "tasks: TaskJudgement[]", 5.55, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 0.64, "accepted_evidence_ids[]", 5.35, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 0.86, "rejected_evidence[]", 5.8, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 1.08, "missing_question_parts[]", 5.6, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.18, y + h - 1.30, "uncovered", 5.8, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.35, y + h - 1.50, "question_parts[]", 5.8, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x + 0.77, y + 0.31, "Coverage only;\nnot truth.", 5.35, VIOLET, "bold", ha="center", linespacing=0.95)

    x2 = sep1 + 0.18
    add_text(ax, x2, y + h - 0.10, "AnswerPacket v3", 8.2, PLUM, "bold")
    add_text(ax, x2, y + h - 0.42, "question · tasks[]", 5.75, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x2 + 0.16, y + h - 0.60, "limitations[]", 5.65, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x2, y + h - 0.82, "uses: EvidenceUse[]", 5.85, VIOLET, "bold", family="DejaVu Sans Mono")
    add_text(ax, x2 + 0.16, y + h - 1.02, "evidence_id · task_id", 5.35, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x2 + 0.16, y + h - 1.21, "role · disposition", 5.35, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x2 + 0.16, y + h - 1.40, "reason_codes[]", 5.35, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x2, y + h - 1.62, "facts: FactAtom[]", 5.85, BLUE_DARK, "bold", family="DejaVu Sans Mono")
    add_text(ax, x2 + 0.16, y + h - 1.81, "id · evidence_id · task_id", 5.25, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x2 + 0.16, y + h - 2.00, "kind · value · field_concept · metadata", 5.0, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x2, y + 0.36, "No raw-facts side channel.", 5.25, PLUM, "bold")
    add_text(ax, x2 + 0.99, y + 0.13, "Only factual input\nto Composer.", 5.05, PLUM, "bold", ha="center", linespacing=0.95)

    x3 = sep2 + 0.18
    add_text(ax, x3, y + h - 0.10, "ComposerOutput", 7.7, PLUM, "bold")
    add_text(ax, x3, y + h - 0.43, "answer · claims[]", 5.45, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x3, y + h - 0.66, "claim", 5.45, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x3 + 0.15, y + h - 0.85, "evidence_ids[]", 5.35, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x3, y + h - 1.10, "limitations[]", 5.35, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x3, y + h - 1.30, "confidence", 5.35, TEXT, family="DejaVu Sans Mono")
    add_text(ax, x3 + 0.70, y + 0.31, "Cited claims;\nexplicit limitations.", 5.25, PLUM, "bold", ha="center", linespacing=0.95)


def build_figure():
    fig, ax = plt.subplots(figsize=(16.7, 6.65))
    ax.set_xlim(0, 16.7)
    ax.set_ylim(0, 6.6)
    ax.set_aspect("equal")
    ax.axis("off")

    # One quiet field frames the complete contract, following the reference paper's hero schematic.
    rounded_box(ax, (0.23, 0.24), 16.24, 5.98, FIELD, LINE, 0.34, 1.05, 0)
    add_text(ax, 0.08, 6.30, "a", 12.0, INK, "bold")
    add_text(ax, 0.58, 5.92, "RNAi AI Assistant — unified evidence contract", 15.0, INK, "bold")
    add_text(ax, 16.04, 5.92, "controlled execution  ·  immutable evidence  ·  cited output", 7.4, MUTED, ha="right")

    # Main evidence path. Every arrow proceeds left-to-right; only local leaders descend to schemas.
    question_c = (0.95, 4.55)
    planner_c = (2.18, 4.55)
    intent_c = (3.77, 4.55)
    gate_c = (4.86, 4.55)
    speech_bubble(ax, *question_c)
    planner_document(ax, *planner_c)
    executable_hex(ax, *intent_c)
    runtime_gate(ax, *gate_c)

    arrow(ax, (1.46, 4.55), (1.72, 4.55), TEAL, 1.35)
    arrow(ax, (2.65, 4.55), (3.20, 4.55), AMBER, 1.35)
    add_text(ax, 2.92, 4.82, "Compiler", 6.9, AMBER, "bold", ha="center")
    arrow(ax, (4.30, 4.55), (4.55, 4.55), AMBER, 1.35)

    add_text(ax, question_c[0], 3.82, "Research\nquestion", 7.7, TEAL, "bold", ha="center", linespacing=1.0)
    add_text(ax, planner_c[0], 3.82, "PlannerOutput", 7.7, TEAL, "bold", ha="center")
    add_text(ax, intent_c[0], 3.83, "ExecutableIntent\nv3", 7.2, AMBER, "bold", ha="center", linespacing=0.92)
    add_text(ax, gate_c[0], 3.82, "Runtime gate", 7.6, AMBER, "bold", ha="center")

    # Selected read-only tool families: a true branch-and-converge topology.
    split_x, tool_x, collect_x = 5.35, 5.57, 7.20
    lane_ys = [5.05, 4.66, 4.27, 3.88]
    segment(ax, (5.16, 4.55), (split_x, 4.55), AMBER, 1.3, 4)
    segment(ax, (split_x, lane_ys[-1]), (split_x, lane_ys[0]), LINE, 1.1, 3)
    segment(ax, (collect_x, lane_ys[-1]), (collect_x, lane_ys[0]), LINE, 1.1, 3)
    tool_lane(ax, tool_x, lane_ys[0], "Entity grounding", target_icon, TEAL)
    tool_lane(ax, tool_x, lane_ys[1], "Rows + text", table_text_icon, BLUE)
    tool_lane(ax, tool_x, lane_ys[2], "Aggregates", bars_icon, BLUE_DARK)
    tool_lane(ax, tool_x, lane_ys[3], "Numeric effects", effect_icon, PLUM)
    for yy in lane_ys:
        arrow(ax, (split_x, yy), (tool_x, yy), LINE, 1.0, 7, 4)
        arrow(ax, (tool_x + 1.46, yy), (collect_x, yy), LINE, 1.0, 7, 4)
    bracket_label(ax, 5.38, 7.20, 5.39, "one or more read-only families", MUTED)

    # Gate rejection becomes evidence without masquerading as a tool invocation.
    reject_y = 3.52
    segment(ax, (split_x, lane_ys[-1]), (split_x, reject_y), RUST, 0.95, 3)
    arrow(ax, (split_x, reject_y), (collect_x, reject_y), RUST, 0.95, 7, 3)
    ax.add_patch(Polygon([(5.72, reject_y), (5.86, reject_y + 0.13), (6.00, reject_y), (5.86, reject_y - 0.13)], closed=True, facecolor=RUST_LIGHT, edgecolor=RUST, linewidth=0.9, zorder=5))
    add_text(ax, 6.09, reject_y, "gate rejection", 6.5, RUST, "bold", zorder=7)
    segment(ax, (collect_x, reject_y), (collect_x, lane_ys[-1]), LINE, 1.05, 3)

    evidence_x, evidence_y = 7.50, 3.86
    arrow(ax, (collect_x, 4.42), (evidence_x, 4.42), BLUE, 1.45, 10, 4)
    evidence_ledger(ax, evidence_x, evidence_y)
    add_text(ax, evidence_x + 0.60, 3.56, "EvidenceItem", 8.0, BLUE_DARK, "bold", ha="center")
    add_text(ax, evidence_x + 0.60, 3.36, "immutable ledger", 6.6, MUTED, ha="center")

    judge_x, judge_y = 9.10, 4.03
    projection_x, projection_y = 10.51, 4.00
    packet_x, packet_y = 12.12, 3.82
    composer_x, composer_y = 14.45, 4.00

    arrow(ax, (8.79, 4.55), (judge_x, 4.55), VIOLET, 1.25)
    coverage_matrix(ax, judge_x, judge_y)
    add_text(ax, judge_x + 0.54, 3.78, "JudgeOutput", 7.8, VIOLET, "bold", ha="center")
    add_text(ax, judge_x + 0.54, 3.58, "coverage + alignment", 6.4, MUTED, ha="center")

    arrow(ax, (judge_x + 1.08, 4.55), (projection_x, 4.55), VIOLET, 1.25)
    evidence_projection(ax, projection_x, projection_y)
    add_text(ax, projection_x + 0.52, 3.58, "accepted projection", 6.6, MUTED, ha="center")

    arrow(ax, (projection_x + 1.04, 4.55), (packet_x, 4.55), PLUM, 1.25)
    answer_packet(ax, packet_x, packet_y)
    add_text(ax, packet_x + 0.64, 3.57, "single factual input", 6.6, MUTED, ha="center")

    arrow(ax, (packet_x + 1.28, 4.55), (composer_x, 4.55), PLUM, 1.25)
    composer_icon(ax, composer_x, composer_y)
    add_text(ax, composer_x + 0.52, 3.72, "Composer", 7.7, PLUM, "bold", ha="center")

    # Schema leaders are local and vertical, preserving the left-to-right reading path.
    segment(ax, (planner_c[0], 4.04), (planner_c[0], 3.08), TEAL, 0.85, 1)
    segment(ax, (intent_c[0] + 0.15, 4.12), (intent_c[0] + 0.15, 3.04), AMBER, 0.85, 1)
    segment(ax, (evidence_x + 0.60, 3.86), (evidence_x + 0.60, 3.03), BLUE, 0.85, 1)
    segment(ax, (packet_x + 0.64, 3.82), (packet_x + 0.64, 3.02), PLUM, 0.85, 1)

    planner_schema(ax)
    executable_schema(ax)
    evidence_schema(ax)
    answer_schema(ax)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PNG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(SVG_PATH, bbox_inches="tight", pad_inches=0.03)
    fig.savefig(PNG_PATH, dpi=600, bbox_inches="tight", pad_inches=0.03)
    fig.savefig(PDF_PATH, bbox_inches="tight", pad_inches=0.03)
    fig.savefig(
        TIFF_PATH,
        dpi=600,
        bbox_inches="tight",
        pad_inches=0.03,
        pil_kwargs={"compression": "tiff_lzw"},
    )
    plt.close(fig)


if __name__ == "__main__":
    build_figure()
    print(SVG_PATH)
    print(PNG_PATH)
    print(PDF_PATH)
    print(TIFF_PATH)
