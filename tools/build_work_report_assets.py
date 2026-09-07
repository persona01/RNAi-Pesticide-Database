from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "work_report_assets_20260730"
READER_QWEN = ROOT / "docs/paper_evaluation/ai_reader_qwen37_flash_v4r2_20260729/SUITE_EVALUATION.json"
READER_DEEPSEEK = ROOT / "docs/paper_evaluation/ai_reader_deepseek_bare_v4r2_20260729/SUITE_EVALUATION.json"
ASSISTANT_METRICS = ROOT / "tmp/natural_remaining40_automated_metrics_same_standard_v2_20260730.json"

INK = "#1E293B"
MUTED = "#64748B"
LINE = "#94A3B8"
BLUE = "#2563EB"
BLUE_LIGHT = "#DBEAFE"
GREEN = "#16A34A"
GREEN_LIGHT = "#DCFCE7"
ORANGE = "#D97706"
ORANGE_LIGHT = "#FEF3C7"
SLATE_LIGHT = "#E2E8F0"
BG = "#FFFFFF"


def pil_font(size: int, bold: bool = False):
    candidates = [
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf" if bold else "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def apply_figure_style():
    plt.rcParams.update(
        {
            "font.family": ["Microsoft YaHei", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "font.size": 12,
            "axes.titlesize": 16,
            "axes.labelsize": 12,
            "xtick.labelsize": 11,
            "ytick.labelsize": 11,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "legend.frameon": False,
            "xtick.direction": "out",
            "ytick.direction": "out",
            "savefig.dpi": 300,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )


def text_width(draw: ImageDraw.ImageDraw, text: str, font) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def wrap_cn(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for char in text:
        trial = current + char
        if current and text_width(draw, trial, font) > max_width:
            lines.append(current)
            current = char
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def draw_centered_lines(draw, xy, lines, font, fill, line_gap=10):
    x1, y1, x2, y2 = xy
    heights = [draw.textbbox((0, 0), line, font=font)[3] for line in lines]
    total = sum(heights) + line_gap * max(0, len(lines) - 1)
    y = y1 + (y2 - y1 - total) / 2
    for line, height in zip(lines, heights):
        width = text_width(draw, line, font)
        draw.text(((x1 + x2 - width) / 2, y), line, font=font, fill=fill)
        y += height + line_gap


def draw_box(draw, xy, title, subtitle, fill, edge):
    draw.rounded_rectangle(xy, radius=20, fill=fill, outline=edge, width=4)
    x1, y1, x2, y2 = xy
    title_font = pil_font(30, True)
    sub_font = pil_font(22)
    title_lines = wrap_cn(draw, title, title_font, x2 - x1 - 36)
    sub_lines = wrap_cn(draw, subtitle, sub_font, x2 - x1 - 36)
    title_height = len(title_lines) * 40
    y = y1 + (y2 - y1 - title_height - len(sub_lines) * 32 - 12) / 2
    for line in title_lines:
        w = text_width(draw, line, title_font)
        draw.text(((x1 + x2 - w) / 2, y), line, font=title_font, fill=INK)
        y += 40
    y += 8
    for line in sub_lines:
        w = text_width(draw, line, sub_font)
        draw.text(((x1 + x2 - w) / 2, y), line, font=sub_font, fill=MUTED)
        y += 32


def draw_arrow(draw, start, end, color=LINE, width=5):
    draw.line((*start, *end), fill=color, width=width)
    sx, sy = start
    ex, ey = end
    if abs(ex - sx) >= abs(ey - sy):
        direction = 1 if ex >= sx else -1
        points = [(ex, ey), (ex - 18 * direction, ey - 11), (ex - 18 * direction, ey + 11)]
    else:
        direction = 1 if ey >= sy else -1
        points = [(ex, ey), (ex - 11, ey - 18 * direction), (ex + 11, ey - 18 * direction)]
    draw.polygon(points, fill=color)


def draw_title(draw, title, subtitle):
    draw.text((70, 50), title, font=pil_font(44, True), fill=INK)
    draw.text((72, 115), subtitle, font=pil_font(25), fill=MUTED)


def save_table_png(path: Path, title: str, headers: list[str], rows: list[list[str]], widths: list[int]):
    row_h = 92
    header_h = 96
    margin = 70
    title_h = 130
    width = sum(widths) + margin * 2
    height = title_h + header_h + row_h * len(rows) + margin
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)
    draw.text((margin, 38), title, font=pil_font(38, True), fill=INK)
    y = title_h
    x = margin
    for header, col_w in zip(headers, widths):
        draw.rectangle((x, y, x + col_w, y + header_h), fill=INK)
        draw_centered_lines(draw, (x + 8, y + 5, x + col_w - 8, y + header_h - 5), wrap_cn(draw, header, pil_font(23, True), col_w - 24), pil_font(23, True), "white", 5)
        x += col_w
    y += header_h
    for idx, row in enumerate(rows):
        x = margin
        fill = "#F8FAFC" if idx % 2 == 0 else "white"
        for cell, col_w in zip(row, widths):
            draw.rectangle((x, y, x + col_w, y + row_h), fill=fill, outline="#CBD5E1", width=2)
            lines = wrap_cn(draw, cell, pil_font(21), col_w - 24)
            draw_centered_lines(draw, (x + 10, y + 6, x + col_w - 10, y + row_h - 6), lines[:3], pil_font(21), INK, 4)
            x += col_w
        y += row_h
    image.save(path, dpi=(300, 300))


def make_web_inventory_graphic():
    image = Image.new("RGB", (2400, 1200), BG)
    draw = ImageDraw.Draw(image)
    draw_title(draw, "网页端可视化设计总览", "当前激活页面中的图形按“首页—检索页—历史页”组织")
    lanes = [
        ("首页", 210, BLUE_LIGHT, BLUE, [
            ("概览条形图", "数据库规模与五类递送策略"),
            ("扇形分布图 × 2", "害虫目多样性、靶基因分布"),
            ("桑基图", "类型—虫目—基因—效能关系流"),
        ]),
        ("检索页", 560, GREEN_LIGHT, GREEN, [
            ("交互热图", "RNA 类型 × 害虫目，可下钻至物种"),
            ("双热图", "GC 含量 / RNA 长度 × 敲低效率"),
        ]),
        ("历史页", 910, ORANGE_LIGHT, ORANGE, [
            ("时间轴", "RNAi 农药研究与数据库发展节点"),
        ]),
    ]
    for lane_name, y, fill, edge, cards in lanes:
        draw.rounded_rectangle((70, y - 25, 320, y + 220), radius=24, fill=edge)
        draw_centered_lines(draw, (80, y, 310, y + 190), [lane_name], pil_font(34, True), "white")
        x = 390
        for title, subtitle in cards:
            w = 570 if len(cards) <= 2 else 500
            draw_box(draw, (x, y - 25, x + w, y + 220), title, subtitle, fill, edge)
            x += w + 70
    draw.text((72, 1150), "注：RadialTree 组件目前未发现激活页面引用，因此未列入“网页端已包含图形”。", font=pil_font(21), fill=MUTED)
    image.save(OUT / "01_网页端可视化设计总览.png", dpi=(300, 300))


def make_reader_architecture():
    image = Image.new("RGB", (2400, 1280), BG)
    draw = ImageDraw.Draw(image)
    draw_title(draw, "AI Reader 架构：从论文 PDF 到可复核候选记录", "模型负责相关性判断与局部抽取，确定性模块负责校验、规范化、合并与持久化")
    boxes = {
        "上传校验": (70, 255, 335, 420, SLATE_LIGHT, "#475569", "会话、签名、大小、页数"),
        "任务队列": (405, 255, 670, 420, SLATE_LIGHT, "#475569", "领取、进度、重试与取消"),
        "PDF 解析": (740, 255, 1005, 420, SLATE_LIGHT, "#475569", "逐页文本 + 可选 OCR"),
        "相关性分类": (1075, 255, 1360, 420, BLUE_LIGHT, BLUE, "是否相关 + RNAi 策略"),
        "证据窗口": (1430, 255, 1715, 420, SLATE_LIGHT, "#475569", "高相关页 + 邻近上下文"),
        "结构化抽取": (1785, 255, 2090, 420, BLUE_LIGHT, BLUE, "公共字段 + 类别特异字段"),
        "规范化": (1785, 650, 2090, 815, GREEN_LIGHT, GREEN, "物种、基因、阶段、剂量、RNA"),
        "聚合去重": (1430, 650, 1715, 815, GREEN_LIGHT, GREEN, "合并重复 / 拆分冲突条件"),
        "候选记录": (1075, 650, 1360, 815, GREEN_LIGHT, GREEN, "原始视图 + 规范化视图"),
        "人工复核": (740, 650, 1005, 815, ORANGE_LIGHT, ORANGE, "限制、冲突、缺失证据"),
    }
    for name, (x1, y1, x2, y2, fill, edge, subtitle) in boxes.items():
        draw_box(draw, (x1, y1, x2, y2), name, subtitle, fill, edge)
    top = ["上传校验", "任务队列", "PDF 解析", "相关性分类", "证据窗口", "结构化抽取"]
    for left, right in zip(top, top[1:]):
        a = boxes[left]
        b = boxes[right]
        draw_arrow(draw, (a[2], (a[1] + a[3]) // 2), (b[0], (b[1] + b[3]) // 2))
    draw_arrow(draw, (1938, 420), (1938, 650), BLUE)
    draw_arrow(draw, (1785, 732), (1715, 732))
    draw_arrow(draw, (1430, 732), (1360, 732))
    draw_arrow(draw, (1075, 732), (1005, 732), ORANGE)
    draw.rounded_rectangle((70, 965, 2330, 1170), radius=22, fill="#F8FAFC", outline="#CBD5E1", width=3)
    draw.text((105, 1000), "架构要点", font=pil_font(30, True), fill=INK)
    bullets = [
        "证据窗口先缩小阅读范围，再让 LLM 抽取，降低整篇长文输入造成的噪声与遗漏。",
        "输出不是直接入库事实，而是保留原始抽取、规范化结果与限制说明的候选记录。",
        "任务队列与持久化层支持长耗时 PDF 处理、重试、取消和前端状态轮询。",
    ]
    for i, text in enumerate(bullets):
        draw.text((110, 1050 + i * 34), f"• {text}", font=pil_font(22), fill=MUTED)
    image.save(OUT / "02_AI_Reader架构流程图.png", dpi=(300, 300))


def make_assistant_architecture():
    image = Image.new("RGB", (2400, 1280), BG)
    draw = ImageDraw.Draw(image)
    draw_title(draw, "AI Assistant 架构：证据约束型数据库问答", "LLM 只负责语义规划、覆盖判断与表述；事实由受控只读工具和 EvidenceItem 提供")
    boxes = {
        "用户问题": (70, 255, 330, 420, SLATE_LIGHT, "#475569", "问题 + 会话状态"),
        "路由器": (400, 255, 660, 420, SLATE_LIGHT, "#475569", "直答 / 证据 / 澄清"),
        "规划器": (730, 255, 990, 420, BLUE_LIGHT, BLUE, "结构化 ToolIntent"),
        "编译器": (1060, 255, 1320, 420, SLATE_LIGHT, "#475569", "字段与表概念落地"),
        "闸门校验": (1390, 255, 1650, 420, ORANGE_LIGHT, ORANGE, "Schema、角色、依赖、限额"),
        "只读工具": (1720, 255, 2050, 420, GREEN_LIGHT, GREEN, "检索、计数、分布、比较"),
        "证据项": (1720, 650, 2050, 815, GREEN_LIGHT, GREEN, "事实、状态、来源谱系"),
        "判断器": (1390, 650, 1650, 815, BLUE_LIGHT, BLUE, "只判断证据覆盖"),
        "组合器": (1060, 650, 1320, 815, BLUE_LIGHT, BLUE, "仅使用已接受证据"),
        "最终回答": (700, 650, 990, 815, SLATE_LIGHT, "#475569", "Markdown / 表格 / SSE"),
    }
    for name, (x1, y1, x2, y2, fill, edge, subtitle) in boxes.items():
        draw_box(draw, (x1, y1, x2, y2), name, subtitle, fill, edge)
    top = ["用户问题", "路由器", "规划器", "编译器", "闸门校验", "只读工具"]
    for left, right in zip(top, top[1:]):
        a = boxes[left]
        b = boxes[right]
        draw_arrow(draw, (a[2], (a[1] + a[3]) // 2), (b[0], (b[1] + b[3]) // 2))
    draw_arrow(draw, (1885, 420), (1885, 650), GREEN)
    draw_arrow(draw, (1720, 732), (1650, 732))
    draw_arrow(draw, (1390, 732), (1320, 732))
    draw_arrow(draw, (1060, 732), (990, 732))
    draw_arrow(draw, (1520, 650), (1520, 420), ORANGE)
    draw.text((1550, 515), "证据不足 → 补充查询", font=pil_font(21), fill=MUTED)
    draw.rounded_rectangle((70, 965, 2330, 1170), radius=22, fill="#F8FAFC", outline="#CBD5E1", width=3)
    draw.text((105, 1000), "架构要点", font=pil_font(30, True), fill=INK)
    bullets = [
        "检索索引用于 Schema、实体和值的语义落地，不作为最终答案事实来源。",
        "Planner 输出结构化意图；Compiler 与 Gate 以确定性代码限制字段、表组、依赖和只读边界。",
        "Judge 只判断覆盖度，Composer 只消费已接受证据，前端通过 SSE 展示状态、工具进度和最终回答。",
    ]
    for i, text in enumerate(bullets):
        draw.text((110, 1050 + i * 34), f"• {text}", font=pil_font(22), fill=MUTED)
    image.save(OUT / "04_AI_Assistant架构流程图.png", dpi=(300, 300))


def make_reader_performance(qwen, deepseek):
    apply_figure_style()
    metrics = ["精确率", "召回率", "F1"]
    q = [qwen["micro_scores"]["precision"], qwen["micro_scores"]["recall"], qwen["micro_scores"]["f1"]]
    d = [deepseek["micro_scores"]["precision"], deepseek["micro_scores"]["recall"], deepseek["micro_scores"]["f1"]]
    x = np.arange(len(metrics))
    width = 0.32
    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    bars_q = ax.bar(x - width / 2, q, width, label="Qwen3.7-Flash", color="#94A3B8")
    bars_d = ax.bar(x + width / 2, d, width, label="DeepSeek", color=BLUE)
    ax.set_title("同一 V4-R2 十篇论文基准中，DeepSeek 的微平均指标更高", loc="left", pad=18)
    ax.set_ylabel("微平均得分（越高越好）")
    ax.set_xticks(x, metrics)
    ax.set_ylim(0, 1.02)
    ax.set_yticks(np.arange(0, 1.01, 0.2), [f"{v:.0%}" for v in np.arange(0, 1.01, 0.2)])
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(loc="upper right", ncol=2)
    for bars in [bars_q, bars_d]:
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.018, f"{bar.get_height():.1%}", ha="center", va="bottom", fontsize=10)
    fig.text(0.1, 0.01, "n = 10 篇论文；同一 benchmark_version = ai-reader-benchmark-v4-r2；独立 GPT-5.4 判定。", color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(OUT / "03_AI_Reader性能对比图.png", bbox_inches="tight")
    plt.close(fig)


def make_assistant_performance(metrics):
    apply_figure_style()
    systems = metrics["systems"]
    labels = ["完全正确代理率", "部分正确代理率", "组件召回率"]
    direct = [
        systems["direct_sql"]["fully_correct_rate"],
        systems["direct_sql"]["partially_correct_rate"],
        systems["direct_sql"]["component_recall"],
    ]
    v16 = [
        systems["v16"]["fully_correct_rate"],
        systems["v16"]["partially_correct_rate"],
        systems["v16"]["component_recall"],
    ]
    x = np.arange(len(labels))
    width = 0.32
    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    bars_d = ax.bar(x - width / 2, direct, width, label="Direct-SQL 对照组", color="#94A3B8")
    bars_v = ax.bar(x + width / 2, v16, width, label="实际 V16 链路", color=GREEN)
    ax.set_title("统一输出层判定后，V16 完全正确代理率更高", loc="left", pad=18)
    ax.set_ylabel("比例（越高越好；部分正确率除外）")
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 1.02)
    ax.set_yticks(np.arange(0, 1.01, 0.2), [f"{v:.0%}" for v in np.arange(0, 1.01, 0.2)])
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", ncol=2)
    for bars in [bars_d, bars_v]:
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.018, f"{bar.get_height():.1%}", ha="center", va="bottom", fontsize=10)
    fig.text(0.1, 0.01, "n = 40；未使用语义 gold 或独立 GPT 评分。这里是任务覆盖代理指标，不等同于答案语义准确率。", color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(OUT / "05_AI_Assistant性能对比图.png", bbox_inches="tight")
    plt.close(fig)


def write_csvs_and_tables(qwen, deepseek, assistant):
    web_rows = [
        ["首页", "概览条形图", "Target Pest、Pest Order、Target Gene、Entry、Reference"],
        ["首页", "递送策略分布条形图", "SIGS、HIGS、MIGS、VIGS、Others"],
        ["首页", "扇形分布图 × 2", "害虫目物种多样性；靶基因分布"],
        ["首页", "交互桑基图", "Pesticide Type、Pest Order、Gene Type、敲低效率、表型效能"],
        ["检索页", "RNA Type × Pest Order 热图", "支持从害虫目下钻到具体物种"],
        ["检索页", "GC / RNA Length × 敲低效率双热图", "展示分子特征与敲低效率的联合分布"],
        ["历史页", "时间轴", "RNAi 农药研究与数据库发展节点"],
    ]
    with (OUT / "01_网页端图形清单.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["页面", "图形", "展示内容"])
        writer.writerows(web_rows)
    save_table_png(
        OUT / "01_网页端图形清单表.png",
        "网页端图形清单",
        ["页面", "图形", "展示内容"],
        web_rows,
        [240, 470, 1280],
    )

    reader_rows = [
        ["Qwen3.7-Flash", f'{qwen["counts"]["tp"]}', f'{qwen["counts"]["fp"]}', f'{qwen["counts"]["fn"]}', f'{qwen["micro_scores"]["precision"]:.1%}', f'{qwen["micro_scores"]["recall"]:.1%}', f'{qwen["micro_scores"]["f1"]:.1%}', f'{qwen["macro_scores"]["f1"]:.1%}', str(qwen["strict_owner_misbinding_count"])],
        ["DeepSeek", f'{deepseek["counts"]["tp"]}', f'{deepseek["counts"]["fp"]}', f'{deepseek["counts"]["fn"]}', f'{deepseek["micro_scores"]["precision"]:.1%}', f'{deepseek["micro_scores"]["recall"]:.1%}', f'{deepseek["micro_scores"]["f1"]:.1%}', f'{deepseek["macro_scores"]["f1"]:.1%}', str(deepseek["strict_owner_misbinding_count"])],
    ]
    with (OUT / "03_AI_Reader性能数据.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["模型", "TP", "FP", "FN", "微平均精确率", "微平均召回率", "微平均F1", "宏平均F1", "严格owner错配"])
        writer.writerows(reader_rows)
    save_table_png(
        OUT / "03_AI_Reader性能数据表.png",
        "AI Reader 性能对比（10 篇论文，V4-R2）",
        ["模型", "TP", "FP", "FN", "微精确率", "微召回率", "微 F1", "宏 F1", "owner 错配"],
        reader_rows,
        [300, 120, 120, 120, 220, 220, 180, 180, 210],
    )

    systems = assistant["systems"]
    assistant_rows = [
        ["Direct-SQL 对照组", "40", "26 / 65.0%", "14 / 35.0%", "88.33%"],
        ["实际 V16 链路", "40", "30 / 75.0%", "10 / 25.0%", "84.17%"],
    ]
    with (OUT / "05_AI_Assistant性能数据.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["系统", "题数", "完全正确代理", "部分正确代理", "组件召回率"])
        writer.writerows(assistant_rows)
    save_table_png(
        OUT / "05_AI_Assistant性能数据表.png",
        "AI Assistant 统一标准性能对比",
        ["系统", "题数", "完全正确代理", "部分正确代理", "组件召回率"],
        assistant_rows,
        [450, 150, 420, 420, 330],
    )


def write_materials_md(qwen, deepseek, assistant):
    dp = deepseek["micro_scores"]["precision"] - qwen["micro_scores"]["precision"]
    dr = deepseek["micro_scores"]["recall"] - qwen["micro_scores"]["recall"]
    df = deepseek["micro_scores"]["f1"] - qwen["micro_scores"]["f1"]
    content = f"""# 工作汇报 PPT 素材（按页组织）

> 本目录只提供图、表和可复制解释文本，不包含 PPT 文件。所有 PNG 均按 300 dpi 导出。

## 第1页｜网页端设计：网页端包含哪些图

**建议标题：** 网页端以“概览—关系—检索—历史”四类可视化支撑数据库探索

**图：**

- `01_网页端可视化设计总览.png`
- `01_网页端图形清单表.png`

**解释文本：**

网页端当前形成三层可视化。首页用概览条形图展示数据库规模与五类 RNAi 递送策略，用两张扇形分布图展示害虫目物种多样性和靶基因分布，并通过可选择字段的桑基图表达“农药类型—害虫目—基因类型—敲低效率—表型效能”之间的关系。五类数据检索页共享 RNA 类型与害虫目的交互热图，以及 GC 含量、RNA 长度与敲低效率的双热图。历史页用时间轴展示研究与数据库发展节点。代码中存在 RadialTree 组件，但当前未发现激活页面引用，因此不计入已上线图形。

## 第2页｜AI Reader 架构设计

**建议标题：** AI Reader 将长篇 PDF 转换为可追溯、可人工复核的候选记录

**图：** `02_AI_Reader架构流程图.png`

**架构文本：**

AI Reader 采用“确定性预处理 + LLM 局部抽取 + 规范化持久化”的分层架构。上传接口先校验会话、文件签名、大小与页数，并将任务交给后台队列。PDF 解析后，分类器判断论文相关性及 RNAi 策略类别；页面评分器选择高证据页面及邻近上下文，避免整篇长文直接输入造成噪声。抽取器按数据库公共字段和类别特异字段生成结构化 JSON，随后由规范化器统一物种、基因、阶段、剂量和 RNA 类型，再由聚合器合并重复记录或拆分条件冲突。最终输出保留原始抽取、规范化视图和限制说明，供人工复核后入库。

## 第3页｜AI Reader 性能测试

**建议标题：** 同一十篇论文基准中，DeepSeek 的整体抽取质量高于 Qwen3.7-Flash

**图表：**

- `03_AI_Reader性能对比图.png`
- `03_AI_Reader性能数据表.png`

**解释文本：**

在相同的 AI Reader Benchmark V4-R2 十篇论文基准和独立 GPT-5.4 判定下，DeepSeek 的微平均精确率、召回率和 F1 分别为 {deepseek["micro_scores"]["precision"]:.1%}、{deepseek["micro_scores"]["recall"]:.1%} 和 {deepseek["micro_scores"]["f1"]:.1%}；Qwen3.7-Flash 分别为 {qwen["micro_scores"]["precision"]:.1%}、{qwen["micro_scores"]["recall"]:.1%} 和 {qwen["micro_scores"]["f1"]:.1%}。DeepSeek 分别领先 {dp:.1%}、{dr:.1%} 和 {df:.1%}，严格 owner 错配也从 {qwen["strict_owner_misbinding_count"]} 次降至 {deepseek["strict_owner_misbinding_count"]} 次。结果说明 DeepSeek 在减少错误事实和字段归属错配方面更稳定，但两组因标准排除项不同，计分 gold 数分别为 {qwen["scored_gold_fact_count"]} 与 {deepseek["scored_gold_fact_count"]}，汇报时应保留这一口径说明。

## 第4页｜AI Assistant 架构设计

**建议标题：** AI Assistant 通过确定性闸门和只读工具，把自然语言回答绑定到数据库证据

**图：** `04_AI_Assistant架构流程图.png`

**架构文本：**

AI Assistant 的生产链路为“用户问题 → 路由 → Planner → Compiler → Gate → 只读数据库工具 → EvidenceItem → Judge → Composer → SSE 回答”。检索索引只用于补充 Schema、实体和值的语义上下文，不直接充当事实来源。Planner 生成结构化 ToolIntent，Compiler 将概念映射为可执行参数，Gate 以确定性规则检查字段角色、表组、依赖、返回限制和只读安全边界。工具执行结果被封装为带状态和来源谱系的 EvidenceItem；Judge 只判断证据覆盖度，Composer 只使用已接受证据组织 Markdown、表格和限制说明。证据不足时可进入补充查询，前端通过 SSE 展示进度与最终结果。

## 第5页｜AI Assistant 性能测试

**建议标题：** 统一输出层标准下，V16 的完全正确代理率高于 Direct-SQL 对照组

**图表：**

- `05_AI_Assistant性能对比图.png`
- `05_AI_Assistant性能数据表.png`

**解释文本：**

在剩余 40 道自然语言题上，两组使用同一输出层标准，只检查是否生成有效回答、是否选择正确的概念或数据库路径、是否保留数据库来源证据或有效查询结果，不再把 V16 的工具合同、工具顺序或执行合同作为准确率限制。实际 V16 链路的完全正确代理率为 {assistant["systems"]["v16"]["fully_correct_rate"]:.1%}，高于 Direct-SQL 的 {assistant["systems"]["direct_sql"]["fully_correct_rate"]:.1%}；Direct-SQL 的组件召回率为 {assistant["systems"]["direct_sql"]["component_recall"]:.2%}，略高于 V16 的 {assistant["systems"]["v16"]["component_recall"]:.2%}。分层结果显示，V16 在单字段和单实体问题上更强，而规范化与跨表问题仍是主要改进方向。

**必须保留的口径说明：**

这里的“完全正确”“部分正确”和“召回率”是确定性的任务覆盖代理指标；未使用语义 gold 或独立 GPT 评分，因此不能表述为真实答案语义准确率、事实召回率或数据库行级召回率。

## 数据来源

- 当前代码链路：`src/pages/home/HomePage.vue`、`src/components/Search/BaseSearchPage.vue`、`backend/services/v16/`、`backend/services/ai_reader_pipeline/`
- AI Reader Qwen：`docs/paper_evaluation/ai_reader_qwen37_flash_v4r2_20260729/SUITE_EVALUATION.json`
- AI Reader DeepSeek：`docs/paper_evaluation/ai_reader_deepseek_bare_v4r2_20260729/SUITE_EVALUATION.json`
- AI Assistant：`tmp/natural_remaining40_automated_metrics_same_standard_v2_20260730.json`
- 来源任务：`AI_assistant性能测试 (2)`、`AI_Reader_Qwen结果`、`AI_Reader_deepseek结果`
"""
    (OUT / "工作汇报素材_按页说明.md").write_text(content, encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    qwen = json.loads(READER_QWEN.read_text(encoding="utf-8"))
    deepseek = json.loads(READER_DEEPSEEK.read_text(encoding="utf-8"))
    assistant = json.loads(ASSISTANT_METRICS.read_text(encoding="utf-8"))
    make_web_inventory_graphic()
    make_reader_architecture()
    make_reader_performance(qwen, deepseek)
    make_assistant_architecture()
    make_assistant_performance(assistant)
    write_csvs_and_tables(qwen, deepseek, assistant)
    write_materials_md(qwen, deepseek, assistant)
    print(OUT)


if __name__ == "__main__":
    main()
