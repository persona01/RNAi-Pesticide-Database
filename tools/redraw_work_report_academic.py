from __future__ import annotations

import json
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "work_report_assets_20260730"
OUT = SOURCE / "academic_redesign"
QWEN_PATH = ROOT / "docs/paper_evaluation/ai_reader_qwen37_flash_v4r2_20260729/SUITE_EVALUATION.json"
DEEPSEEK_PATH = ROOT / "docs/paper_evaluation/ai_reader_deepseek_bare_v4r2_20260729/SUITE_EVALUATION.json"
ASSISTANT_PATH = ROOT / "tmp/natural_remaining40_automated_metrics_same_standard_v2_20260730.json"

# CVD-safe, low-saturation palette suitable for methods/results figures.
INK = "#243447"
MUTED = "#66788A"
GRID = "#DCE3E8"
NEUTRAL = "#8A9AA9"
NEUTRAL_LIGHT = "#F3F6F8"
BLUE = "#3B6FB6"
BLUE_LIGHT = "#EAF1FA"
TEAL = "#2A9D8F"
TEAL_LIGHT = "#E8F5F2"
GOLD = "#C58A2A"
GOLD_LIGHT = "#FBF3E3"
PURPLE = "#7A68A6"
PURPLE_LIGHT = "#F0EDF7"


def apply_figure_style():
    plt.rcParams.update(
        {
            "font.family": ["Microsoft YaHei", "Arial", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "font.size": 9,
            "axes.titlesize": 11,
            "axes.labelsize": 9,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "axes.edgecolor": INK,
            "axes.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.direction": "out",
            "ytick.direction": "out",
            "legend.frameon": False,
            "savefig.dpi": 300,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "svg.fonttype": "none",
        }
    )


def canvas():
    fig, ax = plt.subplots(figsize=(13.33, 7.5))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


def save(fig, name: str):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / f"{name}.svg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def header(fig, panel: str, title: str, subtitle: str):
    fig.text(0.045, 0.935, panel, fontsize=13, fontweight="bold", color=INK, va="top")
    fig.text(0.075, 0.935, title, fontsize=14, color=INK, va="top")
    fig.text(0.075, 0.895, subtitle, fontsize=8.5, color=MUTED, va="top")
    fig.add_artist(plt.Line2D([0.045, 0.955], [0.86, 0.86], color=GRID, lw=0.8))


def rounded(ax, x, y, w, h, face, edge, title, subtitle="", lw=1.0):
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.008,rounding_size=0.012",
        facecolor=face,
        edgecolor=edge,
        linewidth=lw,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * 0.62, title, ha="center", va="center", fontsize=8.3, color=INK, fontweight="bold")
    if subtitle:
        ax.text(x + w / 2, y + h * 0.35, subtitle, ha="center", va="center", fontsize=6.8, color=MUTED, linespacing=1.35)
    return patch


def arrow(ax, start, end, color=NEUTRAL, connectionstyle="arc3,rad=0.0", lw=1.1):
    patch = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=10,
        linewidth=lw,
        color=color,
        connectionstyle=connectionstyle,
        shrinkA=2,
        shrinkB=2,
    )
    ax.add_patch(patch)


def browser_frame(ax, x, y, w, h, title):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.003,rounding_size=0.008", facecolor="white", edgecolor=INK, lw=0.9))
    ax.add_patch(Rectangle((x, y + h - 0.045), w, 0.045, facecolor=NEUTRAL_LIGHT, edgecolor="none"))
    for i, c in enumerate(("#D46A6A", "#D6A94A", "#5AA87A")):
        ax.add_patch(plt.Circle((x + 0.018 + i * 0.016, y + h - 0.022), 0.0045, color=c))
    ax.text(x + 0.075, y + h - 0.023, title, fontsize=7.3, color=INK, va="center")


def web_overview():
    fig, ax = canvas()
    header(fig, "a", "网页端可视化分布", "图形按用户任务分布在首页概览、结构化检索和研究历史三个界面")
    xs = [0.045, 0.365, 0.685]
    y, w, h = 0.23, 0.27, 0.54
    titles = ["首页｜概览与关系", "检索页｜条件与效能", "历史页｜时间脉络"]
    for x, title in zip(xs, titles):
        browser_frame(ax, x, y, w, h, title)

    # Home: overview bars, distribution glyph and a small Sankey.
    x = xs[0]
    ax.text(x + 0.018, y + 0.43, "数据库概览", fontsize=7, color=MUTED)
    vals = [0.72, 0.48, 0.66, 0.85, 0.38]
    for i, val in enumerate(vals):
        yy = y + 0.39 - i * 0.035
        ax.add_patch(Rectangle((x + 0.018, yy), 0.11 * val, 0.014, color=BLUE, alpha=0.85))
    ax.text(x + 0.155, y + 0.43, "分布", fontsize=7, color=MUTED)
    for i, val in enumerate([0.07, 0.105, 0.13, 0.155]):
        ax.add_patch(plt.Circle((x + 0.205, y + 0.345), val / 3.2, fill=False, color=TEAL, lw=2.0 - i * 0.25, alpha=0.85))
    ax.text(x + 0.018, y + 0.205, "关系流", fontsize=7, color=MUTED)
    left_nodes = [(x + 0.03, y + 0.15 + i * 0.035) for i in range(3)]
    right_nodes = [(x + 0.225, y + 0.13 + i * 0.04) for i in range(4)]
    for p in left_nodes:
        ax.add_patch(Rectangle((p[0], p[1]), 0.012, 0.025, color=BLUE))
    for p in right_nodes:
        ax.add_patch(Rectangle((p[0], p[1]), 0.012, 0.025, color=TEAL))
    for i, lp in enumerate(left_nodes):
        for j, rp in enumerate(right_nodes):
            if (i + j) % 2 == 0:
                arrow(ax, (lp[0] + 0.012, lp[1] + 0.012), (rp[0], rp[1] + 0.012), color=GRID, lw=0.8)

    # Search: two annotated heatmaps.
    x = xs[1]
    ax.text(x + 0.02, y + 0.43, "RNA 类型 × 害虫目", fontsize=7, color=MUTED)
    heat1 = np.array([[0.1, 0.4, 0.7, 0.2, 0.8], [0.3, 0.9, 0.5, 0.4, 0.2], [0.7, 0.2, 0.3, 0.8, 0.6], [0.2, 0.6, 0.8, 0.3, 0.5]])
    ax.imshow(heat1, extent=(x + 0.02, x + 0.25, y + 0.25, y + 0.405), origin="lower", cmap="Blues", vmin=0, vmax=1, aspect="auto", zorder=2)
    ax.text(x + 0.02, y + 0.205, "分子特征 × 敲低效率", fontsize=7, color=MUTED)
    heat2 = np.array([[0.15, 0.25, 0.6, 0.8, 0.4, 0.2], [0.5, 0.7, 0.9, 0.55, 0.35, 0.25], [0.2, 0.35, 0.5, 0.7, 0.85, 0.6]])
    ax.imshow(heat2, extent=(x + 0.02, x + 0.25, y + 0.065, y + 0.18), origin="lower", cmap="YlGnBu", vmin=0, vmax=1, aspect="auto", zorder=2)

    # History: clean timeline.
    x = xs[2]
    ax.plot([x + 0.055, x + 0.225], [y + 0.25, y + 0.25], color=NEUTRAL, lw=1.2)
    years = ["1998", "2006", "2013", "2020", "2026"]
    for i, year in enumerate(years):
        xx = x + 0.055 + i * 0.0425
        ax.scatter(xx, y + 0.25, s=26, color=BLUE if i < 4 else TEAL, zorder=3)
        offset = 0.055 if i % 2 == 0 else -0.07
        ax.plot([xx, xx], [y + 0.25, y + 0.25 + offset * 0.7], color=GRID, lw=0.8)
        ax.text(xx, y + 0.25 + offset, year, ha="center", va="center", fontsize=6.6, color=INK)
    ax.text(x + 0.055, y + 0.42, "RNAi 农药研究与数据库发展节点", fontsize=7, color=MUTED)

    labels = [
        ("概览条形图 · 分布图 · 桑基图", BLUE),
        ("交互热图 · 分子特征双热图", TEAL),
        ("研究与数据库发展时间轴", GOLD),
    ]
    for x, (label, color) in zip(xs, labels):
        ax.add_patch(Rectangle((x, 0.13), 0.018, 0.008, color=color))
        ax.text(x + 0.027, 0.134, label, fontsize=7.3, color=INK, va="center")
    save(fig, "01_网页端可视化设计_学术版")


def reader_workflow():
    fig, ax = canvas()
    header(fig, "b", "AI Reader：文献到候选记录的证据化流程", "先定位证据，再抽取与规范化；最终结果保留原始视图并进入人工复核")
    phases = [
        (0.045, 0.18, "输入与质量控制", NEUTRAL_LIGHT, NEUTRAL),
        (0.31, 0.31, "证据定位与抽取", BLUE_LIGHT, BLUE),
        (0.66, 0.295, "规范化与复核", TEAL_LIGHT, TEAL),
    ]
    for x, width, label, face, edge in phases:
        ax.add_patch(FancyBboxPatch((x, 0.19), width, 0.58, boxstyle="round,pad=0.006,rounding_size=0.01", facecolor=face, edgecolor="none", alpha=0.72))
        ax.text(x + 0.014, 0.735, label, fontsize=7.5, fontweight="bold", color=edge)

    nodes = [
        (0.065, "PDF 上传", "签名 · 大小 · 页数", NEUTRAL_LIGHT, NEUTRAL),
        (0.195, "任务队列", "状态 · 重试 · 取消", NEUTRAL_LIGHT, NEUTRAL),
        (0.335, "逐页解析", "文本 + 可选 OCR", BLUE_LIGHT, BLUE),
        (0.465, "相关性分类", "相关性 + RNAi 策略", BLUE_LIGHT, BLUE),
        (0.595, "证据窗口", "高分页 + 邻近上下文", BLUE_LIGHT, BLUE),
        (0.725, "字段抽取", "公共字段 + 类别字段", PURPLE_LIGHT, PURPLE),
        (0.855, "规范化聚合", "统一实体 · 合并/拆分", TEAL_LIGHT, TEAL),
    ]
    y, w, h = 0.43, 0.105, 0.17
    for idx, (x, title, subtitle, face, edge) in enumerate(nodes, start=1):
        ax.add_patch(plt.Circle((x + w / 2, y + h + 0.035), 0.014, facecolor=edge, edgecolor="white", lw=0.8, zorder=4))
        ax.text(x + w / 2, y + h + 0.035, str(idx), color="white", fontsize=6.7, ha="center", va="center", fontweight="bold", zorder=5)
        rounded(ax, x, y, w, h, face, edge, title, subtitle)
    for left, right in zip(nodes, nodes[1:]):
        arrow(ax, (left[0] + w, y + h / 2), (right[0], y + h / 2))

    rounded(ax, 0.665, 0.245, 0.14, 0.105, GOLD_LIGHT, GOLD, "候选记录", "原始 + 规范化视图")
    rounded(ax, 0.835, 0.245, 0.12, 0.105, GOLD_LIGHT, GOLD, "人工复核", "限制 · 冲突 · 缺失")
    arrow(ax, (0.907, y), (0.79, 0.35), color=TEAL, connectionstyle="arc3,rad=-0.18")
    arrow(ax, (0.805, 0.298), (0.835, 0.298), color=GOLD)

    ax.text(0.065, 0.125, "证据窗口减少长文噪声", fontsize=8.3, color=INK, fontweight="bold")
    ax.text(0.065, 0.09, "模型只处理高相关页及其邻近上下文；确定性模块负责上传校验、实体规范化、条件拆分与持久化。", fontsize=7.3, color=MUTED)
    save(fig, "02_AI_Reader架构_学术版")


def assistant_workflow():
    fig, ax = canvas()
    header(fig, "c", "AI Assistant：受控工具将回答绑定到数据库证据", "模型负责规划、覆盖判断与表述；确定性闸门和只读工具负责事实边界")
    legend = [
        (0.57, BLUE_LIGHT, BLUE, "LLM 阶段"),
        (0.69, NEUTRAL_LIGHT, NEUTRAL, "确定性代码"),
        (0.82, TEAL_LIGHT, TEAL, "数据库证据"),
        (0.93, GOLD_LIGHT, GOLD, "安全闸门"),
    ]
    for x, face, edge, label in legend:
        ax.add_patch(Rectangle((x, 0.805), 0.012, 0.012, facecolor=face, edgecolor=edge, lw=0.8))
        ax.text(x + 0.017, 0.811, label, fontsize=6.7, color=MUTED, va="center", ha="left")

    top = [
        (0.045, "用户问题", "问题 + 会话"),
        (0.175, "路由", "直答 / 证据 / 澄清"),
        (0.305, "规划", "结构化工具意图"),
        (0.435, "编译", "字段与表概念"),
        (0.565, "闸门", "角色 · 依赖 · 限额"),
        (0.695, "只读工具", "检索 · 计数 · 比较"),
    ]
    styles = [
        (NEUTRAL_LIGHT, NEUTRAL),
        (NEUTRAL_LIGHT, NEUTRAL),
        (BLUE_LIGHT, BLUE),
        (NEUTRAL_LIGHT, NEUTRAL),
        (GOLD_LIGHT, GOLD),
        (TEAL_LIGHT, TEAL),
    ]
    y, w, h = 0.52, 0.105, 0.16
    for (x, title, subtitle), (face, edge) in zip(top, styles):
        rounded(ax, x, y, w, h, face, edge, title, subtitle)
    for left, right in zip(top, top[1:]):
        arrow(ax, (left[0] + w, y + h / 2), (right[0], y + h / 2))

    bottom = [
        (0.695, "证据项", "事实 · 状态 · 谱系", TEAL_LIGHT, TEAL),
        (0.565, "判断", "仅评估证据覆盖", BLUE_LIGHT, BLUE),
        (0.435, "组合", "仅使用已接受证据", BLUE_LIGHT, BLUE),
        (0.305, "最终回答", "Markdown · 表格 · SSE", NEUTRAL_LIGHT, NEUTRAL),
    ]
    by, bh = 0.285, 0.14
    for x, title, subtitle, face, edge in bottom:
        rounded(ax, x, by, w, bh, face, edge, title, subtitle)
    arrow(ax, (0.747, y), (0.747, by + bh), color=TEAL)
    for left, right in zip(bottom, bottom[1:]):
        arrow(ax, (left[0], by + bh / 2), (right[0] + w, by + bh / 2))
    arrow(ax, (0.617, by + bh), (0.617, y), color=GOLD, connectionstyle="arc3,rad=0.0")
    ax.text(0.63, 0.47, "证据不足：补充查询", fontsize=6.7, color=GOLD, va="center")

    ax.text(0.045, 0.145, "检索索引只用于语义落地，不作为最终事实来源", fontsize=8.3, color=INK, fontweight="bold")
    ax.text(0.045, 0.108, "Schema、实体和值索引帮助规划器形成受约束意图；最终事实必须来自受控工具返回的证据项。", fontsize=7.3, color=MUTED)
    save(fig, "04_AI_Assistant架构_学术版")


def reader_performance(qwen, deepseek):
    apply_figure_style()
    fig, ax = plt.subplots(figsize=(8.2, 5.0))
    metrics = ["精确率", "F1", "召回率"]
    keys = ["precision", "f1", "recall"]
    q_micro = np.array([qwen["micro_scores"][key] for key in keys])
    d_micro = np.array([deepseek["micro_scores"][key] for key in keys])
    centers = np.arange(len(metrics))[::-1]
    q_papers = {key: np.array([paper[key] for paper in qwen["papers"]]) for key in keys}
    d_papers = {key: np.array([paper[key] for paper in deepseek["papers"]]) for key in keys}
    for yi, label, key, qv, dv in zip(centers, metrics, keys, q_micro, d_micro):
        qy = np.full(10, yi + 0.11)
        dy = np.full(10, yi - 0.11)
        ax.scatter(q_papers[key], qy, s=17, facecolor="white", edgecolor=NEUTRAL, linewidth=0.8, alpha=0.82, zorder=2)
        ax.scatter(d_papers[key], dy, s=18, marker="D", facecolor=BLUE, edgecolor="white", linewidth=0.45, alpha=0.82, zorder=2)
        ax.plot([qv, dv], [yi, yi], color=GRID, lw=2.4, solid_capstyle="round", zorder=1)
        ax.scatter(qv, yi, s=66, facecolor="white", edgecolor=INK, linewidth=1.5, zorder=4)
        ax.scatter(dv, yi, s=68, marker="D", facecolor=BLUE, edgecolor="white", linewidth=0.7, zorder=5)
        ax.text(qv - 0.012, yi + 0.27, f"Qwen {qv:.1%}", ha="right", va="center", fontsize=7.6, color=MUTED)
        ax.text(dv + 0.012, yi + 0.27, f"DeepSeek {dv:.1%}", ha="left", va="center", fontsize=7.6, color=BLUE, fontweight="bold")
        delta_y = yi + 0.31 if yi == centers[-1] else yi - 0.29
        ax.text((qv + dv) / 2, delta_y, f"+{(dv - qv) * 100:.1f} pp", ha="center", va="center", fontsize=7.0, color=INK)
    ax.set_yticks(centers, metrics)
    ax.set_xlim(0.2, 1.02)
    ticks = np.arange(0.2, 1.01, 0.2)
    ax.set_xticks(ticks, [f"{v:.0%}" for v in ticks])
    ax.set_xlabel("得分（高为好）")
    ax.grid(axis="x", color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.set_title("DeepSeek 提高总体微平均指标，但论文间表现仍有差异", loc="left", fontweight="normal", pad=16)
    ax.scatter([], [], s=17, facecolor="white", edgecolor=NEUTRAL, linewidth=0.8, label="Qwen：单篇论文")
    ax.scatter([], [], s=18, marker="D", facecolor=BLUE, edgecolor="white", linewidth=0.45, label="DeepSeek：单篇论文")
    ax.legend(loc="upper left", ncol=1, fontsize=7.2)
    fig.text(0.125, 0.01, "n = 10 篇论文；大点为微平均，小点为单篇得分；标准排除项使部分论文的计分分母不同。", fontsize=7.3, color=MUTED)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    save(fig, "03_AI_Reader性能_学术版")


def assistant_performance(metrics):
    apply_figure_style()
    systems = metrics["systems"]
    labels = ["完全正确代理率 ↑", "组件召回率 ↑", "部分正确代理率 ↓"]
    direct = np.array(
        [
            systems["direct_sql"]["fully_correct_rate"],
            systems["direct_sql"]["component_recall"],
            systems["direct_sql"]["partially_correct_rate"],
        ]
    )
    v16 = np.array(
        [
            systems["v16"]["fully_correct_rate"],
            systems["v16"]["component_recall"],
            systems["v16"]["partially_correct_rate"],
        ]
    )
    y = np.arange(len(labels))[::-1]
    fig, ax = plt.subplots(figsize=(8.0, 4.8))
    for yi, dv, vv in zip(y, direct, v16):
        ax.plot([dv, vv], [yi, yi], color=GRID, lw=3, solid_capstyle="round", zorder=1)
        ax.scatter(dv, yi, s=52, facecolor="white", edgecolor=NEUTRAL, linewidth=1.5, zorder=3)
        ax.scatter(vv, yi, s=58, facecolor=TEAL, edgecolor="white", linewidth=0.8, zorder=4)
        left_val, right_val = sorted([dv, vv])
        if dv <= vv:
            ax.text(dv - 0.018, yi + 0.16, f"Direct-SQL {dv:.1%}", ha="right", fontsize=8, color=MUTED)
            ax.text(vv + 0.018, yi + 0.16, f"V16 {vv:.1%}", ha="left", fontsize=8, color=TEAL, fontweight="bold")
        else:
            ax.text(vv - 0.018, yi + 0.16, f"V16 {vv:.1%}", ha="right", fontsize=8, color=TEAL, fontweight="bold")
            ax.text(dv + 0.018, yi + 0.16, f"Direct-SQL {dv:.1%}", ha="left", fontsize=8, color=MUTED)
        delta = (vv - dv) * 100
        delta_y = yi + 0.22 if yi == y[-1] else yi - 0.18
        ax.text((left_val + right_val) / 2, delta_y, f"{delta:+.1f} pp", ha="center", fontsize=7.2, color=INK)
    ax.set_yticks(y, labels)
    ax.set_xlim(0.18, 0.94)
    ticks = np.arange(0.2, 1.0, 0.1)
    ax.set_xticks(ticks, [f"{v:.0%}" for v in ticks])
    ax.set_xlabel("任务覆盖代理指标")
    ax.grid(axis="x", color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.set_title("V16 完全正确代理率 +10.0 pp，组件召回率 −4.2 pp", loc="left", fontweight="normal", pad=16)
    fig.text(0.125, 0.01, "n = 40；固定样本描述统计，未做显著性检验；指标不等同于答案语义准确率。", fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    save(fig, "05_AI_Assistant性能_学术版")


def three_line_table(name, title, columns, rows, widths):
    apply_figure_style()
    fig, ax = plt.subplots(figsize=(12, max(2.3, 0.55 * len(rows) + 1.35)))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.text(0.055, 0.89, title, fontsize=11, color=INK)
    left, right = 0.055, 0.945
    top, header_y, bottom = 0.76, 0.61, 0.16
    ax.plot([left, right], [top, top], color=INK, lw=1.2)
    ax.plot([left, right], [header_y, header_y], color=INK, lw=0.7)
    ax.plot([left, right], [bottom, bottom], color=INK, lw=1.2)
    total = sum(widths)
    edges = [left]
    for w in widths:
        edges.append(edges[-1] + (right - left) * w / total)
    centers = [(a + b) / 2 for a, b in zip(edges, edges[1:])]
    for x, col in zip(centers, columns):
        ax.text(x, (top + header_y) / 2, col, ha="center", va="center", fontsize=7.8, fontweight="bold", color=INK)
    row_edges = np.linspace(header_y, bottom, len(rows) + 1)
    for i, row in enumerate(rows):
        yc = (row_edges[i] + row_edges[i + 1]) / 2
        if i > 0:
            ax.plot([left, right], [row_edges[i], row_edges[i]], color=GRID, lw=0.5)
        for j, (x, value) in enumerate(zip(centers, row)):
            color = BLUE if (j == 0 and ("DeepSeek" in value or "V16" in value)) else INK
            weight = "bold" if (j == 0 and ("DeepSeek" in value or "V16" in value)) else "normal"
            ax.text(x, yc, "\n".join(textwrap.wrap(str(value), 30)), ha="center", va="center", fontsize=7.6, color=color, fontweight=weight)
    save(fig, name)


def tables(qwen, deepseek):
    web_rows = [
        ["首页", "概览条形图", "数据库规模与五类递送策略"],
        ["首页", "扇形分布图 × 2", "害虫目多样性与靶基因分布"],
        ["首页", "交互桑基图", "类型—虫目—基因—效能关系"],
        ["检索页", "RNA 类型 × 害虫目热图", "可由害虫目下钻至物种"],
        ["检索页", "分子特征 × 敲低效率双热图", "GC 含量、RNA 长度与敲低效率"],
        ["历史页", "时间轴", "RNAi 农药研究与数据库发展节点"],
    ]
    three_line_table("01_网页端图形清单_三线表", "网页端图形清单", ["页面", "图形", "展示内容"], web_rows, [1.0, 2.1, 3.4])
    reader_rows = [
        ["Qwen3.7-Flash", "239", "37", "91", f'{qwen["micro_scores"]["precision"]:.1%}', f'{qwen["micro_scores"]["recall"]:.1%}', f'{qwen["micro_scores"]["f1"]:.1%}', str(qwen["strict_owner_misbinding_count"])],
        ["DeepSeek", "244", "23", "81", f'{deepseek["micro_scores"]["precision"]:.1%}', f'{deepseek["micro_scores"]["recall"]:.1%}', f'{deepseek["micro_scores"]["f1"]:.1%}', str(deepseek["strict_owner_misbinding_count"])],
    ]
    three_line_table("03_AI_Reader性能_三线表", "AI Reader 性能对比（10 篇论文，V4-R2）", ["模型", "TP", "FP", "FN", "精确率", "召回率", "F1", "owner 错配"], reader_rows, [2.2, 0.8, 0.8, 0.8, 1.2, 1.2, 1.0, 1.3])
    assistant_rows = [
        ["Direct-SQL Assistant", "26/40 (65.0%)", "14/40 (35.0%)", "88.3%"],
        ["证据约束型 V16 Assistant", "30/40 (75.0%)", "10/40 (25.0%)", "84.2%"],
    ]
    three_line_table("05_AI_Assistant性能_三线表", "AI Assistant 统一标准性能对比", ["系统", "完全正确代理", "部分正确代理", "组件召回率"], assistant_rows, [2.8, 2.0, 2.0, 1.5])


def write_readme():
    content = """# 学术风格重绘版

本目录采用生物学论文图版风格重新绘制：

- 流程图使用低饱和、色盲友好的固定语义配色；
- 性能图由商务柱状图改为直接标注的配对哑铃图；
- 表格使用无竖线三线表；
- 每张图同时提供 300 dpi PNG 和可缩放 SVG；
- 图内仅保留识别图形所必需的标签，方法口径与限制放入图注或汇报文本。

建议在 PPT 中优先插入 SVG；若软件兼容性有限，再使用 PNG。
"""
    (OUT / "学术版使用说明.md").write_text(content, encoding="utf-8")


def main():
    apply_figure_style()
    qwen = json.loads(QWEN_PATH.read_text(encoding="utf-8"))
    deepseek = json.loads(DEEPSEEK_PATH.read_text(encoding="utf-8"))
    assistant = json.loads(ASSISTANT_PATH.read_text(encoding="utf-8"))
    web_overview()
    reader_workflow()
    reader_performance(qwen, deepseek)
    assistant_workflow()
    assistant_performance(assistant)
    tables(qwen, deepseek)
    write_readme()
    print(OUT)


if __name__ == "__main__":
    main()
