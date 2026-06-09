from __future__ import annotations

import math
import shutil
import textwrap
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(r"D:\Profession\RNAi_Database\project")
WORKDIR = Path(__file__).resolve().parent.parent
OUT_DOCX = ROOT / "AI_assistant_current_database_architecture_report.docx"
ASSET_DIR = WORKDIR / "_docx_build_assets"


def font_candidates() -> list[str]:
    return [
        r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        r"C:\Windows\Fonts\NotoSerifSC-VF.ttf",
    ]


def pick_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for path in font_candidates():
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    if not text:
        return [""]
    paras = text.split("\n")
    out: list[str] = []
    for para in paras:
        if not para:
            out.append("")
            continue
        current = ""
        for ch in para:
            trial = current + ch
            if draw.textbbox((0, 0), trial, font=font)[2] <= max_width:
                current = trial
            else:
                if current:
                    out.append(current)
                current = ch
        if current:
            out.append(current)
    return out


def draw_multiline(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, font, fill, max_width: int, line_gap: int = 6):
    lines = wrap_text(draw, text, font, max_width)
    top = y
    for line in lines:
        draw.text((x, top), line, font=font, fill=fill)
        top += font.size + line_gap
    return top


def rounded_box(draw: ImageDraw.ImageDraw, xy, radius, fill, outline, width=2):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def arrow(draw: ImageDraw.ImageDraw, start, end, fill, width=3):
    draw.line([start, end], fill=fill, width=width)
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    angle = math.atan2(dy, dx)
    head_len = 14
    head_angle = math.pi / 7
    p1 = (
        end[0] - head_len * math.cos(angle - head_angle),
        end[1] - head_len * math.sin(angle - head_angle),
    )
    p2 = (
        end[0] - head_len * math.cos(angle + head_angle),
        end[1] - head_len * math.sin(angle + head_angle),
    )
    draw.polygon([end, p1, p2], fill=fill)


def make_architecture_image(out_path: Path):
    w, h = 1800, 820
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = pick_font(34)
    body_font = pick_font(22)
    small_font = pick_font(18)
    accent = "#2f7d61"
    dark = "#15231c"
    muted = "#587062"
    pale = "#eef7f2"
    pale2 = "#f6fbf8"

    draw.text((w // 2, 24), "AI Assistant 总体架构", font=title_font, fill=dark, anchor="ma")
    draw.text((w // 2, 72), "用户输入 -> Flask API -> 路由编排 -> 检索/规划/校验 -> PostgreSQL -> 答案合成", font=small_font, fill=muted, anchor="ma")

    boxes = [
        (60, 220, 250, 330, "用户输入\n前端 ChatWidget / AssistantPage", pale),
        (300, 220, 490, 330, "API 保护层\n限流 / 超时 / 线程池", pale2),
        (540, 220, 730, 330, "能力路由\nproduct_help / database_query", pale),
        (780, 220, 970, 330, "检索与槽位绑定\nHybrid Retriever + Trusted Slot Binder", pale2),
        (1020, 220, 1210, 330, "计划与校验\nPlan Skeleton + Validator", pale),
        (1260, 220, 1450, 330, "SQL 生成\nSqlBuilder / 参数化查询", pale2),
        (1500, 220, 1690, 330, "PostgreSQL\n真实执行", pale),
    ]
    for x1, y1, x2, y2, text, fill in boxes:
        rounded_box(draw, (x1, y1, x2, y2), 20, fill, accent, 3)
        draw_multiline(draw, x1 + 16, y1 + 18, text, body_font, dark, x2 - x1 - 32, line_gap=6)

    for i in range(len(boxes) - 1):
        x1, y1, x2, y2, *_ = boxes[i]
        nx1, ny1, nx2, ny2, *_ = boxes[i + 1]
        arrow(draw, (x2 + 8, (y1 + y2) // 2), (nx1 - 8, (ny1 + ny2) // 2), accent, 4)

    side_boxes = [
        (300, 470, 730, 610, "概念回答 / 页面跳转 / 产品帮助", "回答编排不进入 SQL"),
        (780, 470, 1210, 610, "澄清 / 稀有实体保护", "不明确时返回 clarify"),
        (1260, 470, 1690, 610, "Response Synthesizer\nMarkdown / 表格 / metadata", "前端直接消费"),
    ]
    for x1, y1, x2, y2, title, subtitle in side_boxes:
        rounded_box(draw, (x1, y1, x2, y2), 18, "#ffffff", "#b8d3c5", 2)
        draw_multiline(draw, x1 + 18, y1 + 18, title, body_font, dark, x2 - x1 - 36, line_gap=6)
        draw_multiline(draw, x1 + 18, y1 + 66, subtitle, small_font, muted, x2 - x1 - 36, line_gap=4)

    arrow(draw, (970, 330), (970, 470), accent, 4)
    arrow(draw, (1210, 330), (1210, 470), accent, 4)
    arrow(draw, (1450, 330), (1450, 470), accent, 4)
    draw.text((w // 2, 700), "核心思想：把大模型放在“规划与表达”位置，把可验证的数据库执行放在受控边界之内。", font=small_font, fill=muted, anchor="ma")
    img.save(out_path)


def make_layers_image(out_path: Path):
    w, h = 1600, 1500
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = pick_font(34)
    header_font = pick_font(24)
    body_font = pick_font(19)
    small_font = pick_font(16)
    accent = "#2f7d61"
    dark = "#15231c"
    muted = "#53645b"
    fill_a = "#f2faf5"
    fill_b = "#eef7f2"
    fill_c = "#ffffff"

    draw.text((w // 2, 26), "AI Assistant 分层技术思路", font=title_font, fill=dark, anchor="ma")
    draw.text((w // 2, 72), "从前端到数据库的每一层都尽量做成“可约束、可校验、可回退”的形态", font=small_font, fill=muted, anchor="ma")

    layers = [
        ("1. 前端交互层", "AssistantPage / ChatWidget / MarkdownAnswer\n负责收集对话、展示 Markdown / 表格 / 跳转动作。", fill_a),
        ("2. API 保护层", "POST /ai/chat、线程池、超时与限流\n先保护服务，再进入 LLM 编排。", fill_b),
        ("3. 能力路由层", "识别 product_help / concept_answer / database_query\n先判定问题类型，再决定是否进入数据库链路。", fill_a),
        ("4. 混合检索层", "检索 schema、entity、value、gene 与相似 query 模式\n为后续规划提供上下文。", fill_b),
        ("5. 槽位绑定层", "TrustedSlotBinder 把上下文变成可信 BoundSlot\n把模糊文本收敛为安全 SQL 条件。", fill_a),
        ("6. Tool-Plan 规划层", "PlanGenerationPipeline 生成 single/multi subplans\nLLM 写 proposal，后端 guard 只验证和拒绝。", fill_b),
        ("7. 后置保护层", "PlanPosthocGuard / rarity gate / pending clarification\n缺字段或冲突时再生成或返回校验错误。", fill_a),
        ("8. 计划校验与 SQL 层", "PlanPosthocGuard + SqlBuilder\n拒绝非法表列，生成参数化 PostgreSQL 查询。", fill_b),
        ("9. 执行与合成层", "ToolExecutor / ResultNormalizer / ResponseSynthesizer\n输出 Markdown、表格、metadata 和 searchable_focus。", fill_a),
        ("10. 计划图执行层", "PlanGraphExecutor\n执行 planner 返回的多 subplan 图。", fill_b),
    ]

    top = 128
    gap = 14
    left_x = 70
    right_x = 1530
    for idx, (title, body, fill) in enumerate(layers):
        row_h = 106 if idx not in {0, 8} else 120
        rounded_box(draw, (left_x, top, right_x, top + row_h), 18, fill, accent, 2)
        draw.text((98, top + 18), title, font=header_font, fill=dark)
        draw_multiline(draw, 98, top + 52, body, body_font, dark, right_x - 140, line_gap=5)
        if idx < len(layers) - 1:
            arrow(draw, (w // 2, top + row_h + 3), (w // 2, top + row_h + gap - 3), accent, 4)
        top += row_h + gap

    img.save(out_path)


def make_histogram_image(out_path: Path):
    w, h = 1400, 820
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = pick_font(34)
    body_font = pick_font(22)
    small_font = pick_font(18)
    accent = "#2f7d61"
    grid = "#e5eee8"
    dark = "#15231c"
    muted = "#53645b"

    buckets = [
        ("0-25", 7),
        ("25-35", 29),
        ("35-45", 11),
        ("45-60", 2),
        ("60-100", 1),
    ]
    max_count = 30
    left, top, right, bottom = 120, 120, 1280, 640
    draw.text((w // 2, 30), "v8 Probe Batch Latency Histogram", font=title_font, fill=dark, anchor="ma")
    draw.text((w // 2, 72), "50 cases, bucketed by elapsed_ms", font=small_font, fill=muted, anchor="ma")

    draw.line((left, bottom, right, bottom), fill="#394b43", width=2)
    draw.line((left, top, left, bottom), fill="#394b43", width=2)

    for tick in range(0, max_count + 1, 5):
        y = bottom - (bottom - top) * tick / max_count
        draw.line((left - 6, y, right, y), fill=grid if tick else "#394b43", width=1)
        draw.text((left - 18, y), str(tick), font=small_font, fill=dark, anchor="rm")

    bar_w = 160
    gap = 48
    start_x = 160
    scale = (bottom - top) / max_count
    counts = [c for _, c in buckets]
    for i, (label, count) in enumerate(buckets):
        x1 = start_x + i * (bar_w + gap)
        x2 = x1 + bar_w
        bar_h = count * scale
        y1 = bottom - bar_h
        color = ["#9bc9b4", "#2f7d61", "#6fb08f", "#a8d2c0", "#c5dfd1"][i]
        draw.rounded_rectangle((x1, y1, x2, bottom), radius=10, fill=color)
        draw.text((x1 + bar_w / 2, y1 - 20), str(count), font=body_font, fill=dark, anchor="ma")
        draw.text((x1 + bar_w / 2, bottom + 18), label, font=body_font, fill=dark, anchor="ma")

    draw.text((w // 2, 748), "elapsed_ms bucket", font=small_font, fill=muted, anchor="ma")
    draw.text((34, top + 18), "case count", font=small_font, fill=muted)
    img.save(out_path)


def set_run_font(run, name: str, size: int = 10.5, bold: bool = False, color: str = "000000"):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def style_paragraph(paragraph, font_name: str = "Microsoft YaHei", size: int = 10.5, bold: bool = False, color: str = "000000"):
    for run in paragraph.runs:
        set_run_font(run, font_name, size=size, bold=bold, color=color)


def add_paragraph(doc, text, style=None, align=None, font_name="Microsoft YaHei", size=10.5, bold=False, color="000000", space_after=6, space_before=0, line_spacing=1.18):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    p.paragraph_format.line_spacing = line_spacing
    r = p.add_run(text)
    set_run_font(r, font_name, size=size, bold=bold, color=color)
    return p


def set_cell_text(cell, text, font_name="Microsoft YaHei", size=9, bold=False, color="000000", align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    for idx, line in enumerate(text.split("\n")):
        p = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        r = p.add_run(line)
        set_run_font(r, font_name, size=size, bold=bold, color=color)


def set_table_geometry(table, widths_cm: list[float]):
    table.autofit = False
    table.allow_autofit = False
    for row in table.rows:
        for idx, width_cm in enumerate(widths_cm):
            row.cells[idx].width = Cm(width_cm)


def shade_cell(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_page_margins(section):
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.85)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.space_before = Pt(4)
    r = p.add_run(text)
    set_run_font(r, "Microsoft YaHei", size=9.5, bold=False, color="5A6B61")


def build_docx():
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    arch_img = ASSET_DIR / "ai_assistant_architecture.png"
    layer_img = ASSET_DIR / "ai_assistant_layers.png"
    hist_img = ASSET_DIR / "v8_latency_histogram.png"
    make_architecture_image(arch_img)
    make_layers_image(layer_img)
    make_histogram_image(hist_img)

    doc = Document()
    section = doc.sections[0]
    set_page_margins(section)

    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)

    for style_name, size, bold in [("Title", 20, True), ("Heading 1", 14, True), ("Heading 2", 12, True)]:
        style = doc.styles[style_name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = bold
        if style_name != "Title":
            style.paragraph_format.space_before = Pt(10)
            style.paragraph_format.space_after = Pt(6)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(4)
    title.paragraph_format.space_before = Pt(0)
    r = title.add_run("当前数据库 AI Assistant 架构整理")
    set_run_font(r, "Microsoft YaHei", size=20, bold=True, color="1E3A2C")

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(14)
    subtitle.paragraph_format.space_before = Pt(0)
    subtitle.add_run("生成日期：2026-05-29    代码基线：D:\\Profession\\RNAi_Database\\project\\quasar-main").font.size = Pt(9.5)
    for run in subtitle.runs:
        set_run_font(run, "Microsoft YaHei", size=9.5, color="5A6B61")

    note = doc.add_paragraph()
    note.paragraph_format.space_after = Pt(10)
    note.alignment = WD_ALIGN_PARAGRAPH.LEFT
    rr = note.add_run("说明：本文档按“实现目标 -> 架构层技术思路 -> 批次压力测试结果”的顺序整理，图片与表格均取自当前工作区的实现与探针结果。")
    set_run_font(rr, "Microsoft YaHei", size=10.5, color="24332B")

    add_paragraph(doc, "1. 实现目标", style="Heading 1", size=14, bold=True)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.18
    text = (
        "当前 AI Assistant 的目标不是让大模型直接操作数据库，而是把自然语言问题稳定地转换为受控、可校验、可执行的数据库查询或产品说明回答。"
        "整体目标可以拆为四类："
    )
    rr = p.add_run(text)
    set_run_font(rr, "Microsoft YaHei", size=10.5)

    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    set_table_geometry(table, [4.4, 8.0])
    hdr = table.rows[0].cells
    set_cell_text(hdr[0], "目标", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(hdr[1], "说明", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    shade_cell(hdr[0], "DDEEE5")
    shade_cell(hdr[1], "DDEEE5")
    rows = [
        ("自然语言访问 RNAi 数据库", "用户可以用英文或中文询问 SIGS、HIGS、MIGS、VIGS、Others 数据表中的记录、统计、比较和证据问题。"),
        ("降低 LLM 幻觉风险", "LLM 主要用于回答组织和兜底规划；数据库查询路径由路由、索引、槽位绑定、骨架计划、校验器和 SQL Builder 共同约束。"),
        ("支持复杂查询形态", "当前链路覆盖 record lookup、aggregate query、evidence lookup、compare、rank、distribution、frontend navigation、product help 和 concept answer。"),
        ("前端可直接消费结果", "后端返回 Markdown、SQL 结果表、metadata、searchable_focus 和多任务标记；前端可展示表格，也可打开对应数据浏览页。"),
    ]
    for a, b in rows:
        row = table.add_row().cells
        set_cell_text(row[0], a)
        set_cell_text(row[1], b)

    add_paragraph(doc, "2. 总体架构图", style="Heading 1", size=14, bold=True)
    doc.add_picture(str(arch_img), width=Inches(6.55))
    add_caption(doc, "图1  AI Assistant 总体架构")
    add_paragraph(
        doc,
        "总体数据流：用户输入进入 Vue/Quasar 前端，经 /ai/chat 进入 Flask API；API 层做限流、超时和线程池隔离；"
        "get_ai_response 作为编排中心，按能力路由进入产品帮助、概念回答、页面跳转、单任务数据库查询或多任务查询；"
        "数据库查询路径再经过检索、槽位绑定、计划骨架、校验、SQL 生成、PostgreSQL 执行和答案合成。",
        size=10.2,
        space_after=10,
    )

    add_paragraph(doc, "3. 分层技术思路", style="Heading 1", size=14, bold=True)
    doc.add_picture(str(layer_img), width=Inches(6.55))
    add_caption(doc, "图2  AI Assistant 分层技术图")

    layer_sections = [
        (
            "3.1 前端交互层",
            "对应文件：src/pages/Tools/AssistantPage.vue、src/components/AIassistant/ChatWidget.vue、src/components/AIassistant/MarkdownAnswer.vue。",
            "技术思路：前端提供两个入口，一个是完整 Assistant 页面，一个是全站悬浮 ChatWidget。两者都把会话消息整理为 OpenAI-style messages 后调用 sendAiChatMessage。响应侧兼容 Markdown、SQL 代码块、SQL 结果表、JSON 路由意图、错误重试和 searchable_focus。当后端返回表范围时，前端可以把 AI 上下文写入 sessionStorage，再打开对应搜索页并带上 aiNav 查询参数。",
        ),
        (
            "3.2 API 保护层",
            "对应文件：backend/api/ai_routes.py、backend/services/request_limiter.py。",
            "技术思路：POST /ai/chat 是主入口。它先按客户端 IP 做窗口限流和日限额控制，然后用 ThreadPoolExecutor(max_workers=4) 执行 get_ai_response，并用 AI_CHAT_TIMEOUT_SECONDS 做整体超时保护。SQL 模式关闭时，接口会剥离 SQL 查询、SQL 结果和数据字段，避免前端继续展示数据库执行细节。/sql/execute 只允许在非生产、显式开启直连执行时使用，并通过 PlanValidator.validate_sql_string 限制为只读 SELECT/WITH。",
        ),
        (
            "3.3 能力路由层",
            "对应文件：backend/services/capability_router.py。",
            "技术思路：路由层先把问题归到顶层能力：product_help、concept_answer、frontend_navigation、database_query 或 ambiguous_capability。它依赖规则、关键词、表名显式提及、查询表面归一化和数据动作词，而不是让查询模式向量直接决定 SQL/非 SQL 边界。进入数据库查询后，路由层再细分为 record_lookup、aggregate_query、evidence_lookup 等子能力。",
        ),
        (
            "3.4 混合检索层",
            "对应文件：backend/services/hybrid_retriever.py、backend/services/ai_indexes/*。",
            "技术思路：检索层不是直接给答案，而是给后续规划提供上下文和候选证据。它同时检索 schema 字段、实体名称、基因、枚举值/规范值、查询模式向量和产品帮助文档。查询模式索引用于找相似问题模板，schema/entity/value/gene 索引用于把用户表达映射到数据库中的表、列和值。检索结果统一放入 hints/context，供槽位绑定、计划骨架和必要时的 LLM 调用使用。",
        ),
        (
            "3.5 槽位绑定层",
            "对应文件：backend/services/trusted_slot_binder.py。",
            "技术思路：这是模糊检索到 SQL 过滤条件之间的安全边界。TrustedSlotBinder 只把可信实体来源、schema 字段模式、上下文模式和规范值映射转换成 BoundSlot。每个槽位带 column、value、operator、source、confidence、slot_type 和 table_scope。后续 SQL filter 只能来自这些可信槽位，从而降低把普通文本误绑定成数据库条件的风险。",
        ),
        (
            "3.6 Tool-Plan 规划层",
            "对应文件：backend/services/plan_generation_pipeline.py、backend/services/tool_registry.py。",
            "技术思路：系统把 CapabilityRouter、TrustedSlotBinder、SemanticIR 和检索提示作为 PlanningEvidence 交给 PlanGenerationPipeline。LLM 必须显式返回 plan_type、subplans、tool、intent、input 和 evidence_refs；后端不再生成 deterministic skeleton，也不静默补全缺失字段。",
        ),
        (
            "3.7 后置保护与澄清层",
            "对应文件：backend/services/plan_posthoc_guard.py、backend/services/rarity_gate.py、backend/services/pending_clarification_store.py。",
            "技术思路：PlanPosthocGuard 检查 trusted slot 覆盖、能力路由冲突、工具合同和 SQL 可编译性。首次缺字段时可触发一次 planner regeneration；二次仍不合格则返回 validation error。边界不清时通过 assistant.clarify 或 pending clarification 处理，而不是用后端修复器静默改 plan。",
        ),
        (
            "3.8 计划校验与 SQL 生成层",
            "对应文件：backend/services/plan_validator.py、backend/services/sql_builder.py。",
            "技术思路：PlanPosthocGuard 和 SqlBuilder 共同构成 SQL 前边界，拒绝非法表、非法列、非法操作符、分类效率字段上的数值聚合，以及未由可信槽位支持的 SQL filter。SqlBuilder 只根据通过校验的 tool-plan input 生成参数化 PostgreSQL 查询；多表查询使用 UNION ALL，聚合/分组场景会包一层 source 子查询。SQL 字符串不是由 LLM 直接输出。",
        ),
        (
            "3.9 执行与答案合成层",
            "对应文件：backend/services/tool_executor.py、backend/services/result_normalizer.py、backend/services/response_synthesizer.py、backend/services/answer_summarizer.py。",
            "技术思路：ToolExecutor 只执行 ToolRegistry 白名单工具，例如 data.query_records、data.aggregate_records、data.compare_records、assistant.answer_concept、assistant.clarify 和 ui.open_table。SQL 执行后返回 columns、rows、row_count 和 generated_sql。ResultNormalizer 统一单任务或多任务结果形态；ResponseSynthesizer 生成 Markdown、表格 payload、metadata、searchable_focus 和多任务统计。前端因此可以同时展示自然语言总结、结构化表格和“打开搜索页”的动作。",
        ),
        (
            "3.10 计划图执行层",
            "对应文件：backend/services/plan_graph_executor.py。",
            "技术思路：多任务不再由前置拆分器分流。PlanGenerationPipeline 统一决定 single 或 multi，并返回带 dependency、depends_on、tool、intent 和 input 的 subplans。PlanGraphExecutor 只执行已经通过 guard 的计划图；planner 失败返回 validation error，不回落到旧 scheduler。",
        ),
    ]
    for title_text, refs, body in layer_sections:
        add_paragraph(doc, title_text, style="Heading 2", size=12, bold=True)
        add_paragraph(doc, refs, size=10.1, color="4D5D55", space_after=2)
        add_paragraph(doc, body, size=10.4, space_after=6)

    add_paragraph(doc, "4. 批次压力测试结果", style="Heading 1", size=14, bold=True)
    add_paragraph(doc, "4.1 批次总览", style="Heading 2", size=12, bold=True)

    overview = doc.add_table(rows=1, cols=10)
    overview.style = "Table Grid"
    set_table_geometry(overview, [2.8, 2.6, 1.0, 1.0, 1.0, 1.0, 1.2, 1.2, 1.2, 2.4])
    headers = ["批次", "生成时间", "用例数", "通过", "失败", "通过率", "平均耗时", "最小耗时", "最大耗时", "说明"]
    for cell, text in zip(overview.rows[0].cells, headers):
        set_cell_text(cell, text, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        shade_cell(cell, "DDEEE5")
    overview_rows = [
        ["v5 after v7 normalization", "2026-05-28 20:11:32 +0800", "150", "150", "0", "100.0%", "33.98ms", "22.35ms", "59.27ms", "旧复杂逻辑批次在新归一化后全通过。"],
        ["v6 after v7 normalization", "2026-05-28 20:11:17 +0800", "100", "99", "1", "99.0%", "32.73ms", "0.30ms", "60.93ms", "全链路探针稳定，仅 1 个合同差异。"],
        ["v7 after normalization", "2026-05-28 20:11:15 +0800", "50", "45", "5", "90.0%", "31.60ms", "17.68ms", "50.20ms", "归一化后通过率稳定在 90%。"],
        ["v7 after binder upgrade", "2026-05-28 21:11:19 +0800", "50", "45", "5", "90.0%", "31.88ms", "17.37ms", "48.40ms", "槽位绑定升级后耗时基本不变。"],
        ["v8 slot coverage", "2026-05-28 22:24:38 +0800", "50", "40", "10", "80.0%", "33.02ms", "22.23ms", "91.43ms", "最新覆盖批次更偏槽位边界和复合条件，失败集中在 probe contract。"],
    ]
    for row_data in overview_rows:
        row = overview.add_row().cells
        for idx, value in enumerate(row_data):
            align = WD_ALIGN_PARAGRAPH.LEFT if idx in {0, 1, 9} else WD_ALIGN_PARAGRAPH.CENTER
            set_cell_text(row[idx], value, size=8.8 if idx == 9 else 9.2, align=align)

    add_paragraph(doc, "4.2 v8 批次分组", style="Heading 2", size=12, bold=True)
    grp = doc.add_table(rows=1, cols=5)
    grp.style = "Table Grid"
    set_table_geometry(grp, [2.8, 1.1, 1.0, 1.0, 1.4])
    for cell, text in zip(grp.rows[0].cells, ["分组", "用例数", "通过", "失败", "平均耗时"]):
        set_cell_text(cell, text, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        shade_cell(cell, "DDEEE5")
    grp_rows = [
        ["single_base", "20", "17", "3", "34.33ms"],
        ["single_evidence", "3", "2", "1", "28.72ms"],
        ["single_specific", "15", "14", "1", "28.43ms"],
        ["compound_multi", "12", "7", "5", "37.66ms"],
    ]
    for row_data in grp_rows:
        row = grp.add_row().cells
        for idx, value in enumerate(row_data):
            set_cell_text(row[idx], value, size=9.2, align=WD_ALIGN_PARAGRAPH.CENTER if idx else WD_ALIGN_PARAGRAPH.LEFT)

    add_paragraph(
        doc,
        "v8 失败层分布：sub_capability 2 例，probe_contract 8 例。说明当前实现的主链路性能稳定，但 v8 新增的槽位合同更严格，复合多条件、字段 present/available、同一句中多个效率或证据字段绑定仍是主要改进点。",
        size=10.2,
        space_after=6,
    )

    add_paragraph(doc, "4.3 v8 耗时直方图", style="Heading 2", size=12, bold=True)
    doc.add_picture(str(hist_img), width=Inches(6.4))
    add_caption(doc, "图3  v8 耗时直方图")
    add_paragraph(
        doc,
        "v8 共有 50 个用例，耗时主要集中在 25-35ms 区间（29 例），35-45ms 区间 11 例。最大值 91.43ms，来自最新批次中的单个较慢用例；整体仍处于规则/索引/SQL 主导链路的毫秒级范围。",
        size=10.2,
        space_after=8,
    )

    add_paragraph(doc, "4.4 速度探针摘要", style="Heading 2", size=12, bold=True)
    add_paragraph(
        doc,
        "速度探针文件生成于 2026-05-28 12:44:44 +0800，共 24 个用例，按 4 个复杂度 tier 分组，每个用例 1 次运行，无 warmup。整体统计：min 1.87ms，median 21.05ms，mean 150.19ms，p95 39.25ms，max 3107.00ms。",
        size=10.2,
        space_after=6,
    )
    tier = doc.add_table(rows=1, cols=7)
    tier.style = "Table Grid"
    set_table_geometry(tier, [1.2, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0])
    for cell, text in zip(tier.rows[0].cells, ["Tier", "用例数", "min", "median", "mean", "p95", "max"]):
        set_cell_text(cell, text, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        shade_cell(cell, "DDEEE5")
    tier_rows = [
        ["tier_1", "6", "1.87ms", "21.75ms", "23.09ms", "38.91ms", "39.75ms"],
        ["tier_2", "6", "18.68ms", "23.12ms", "537.56ms", "2338.01ms", "3107.00ms"],
        ["tier_3", "6", "17.83ms", "21.05ms", "21.58ms", "26.39ms", "26.93ms"],
        ["tier_4", "6", "14.02ms", "17.82ms", "18.54ms", "23.98ms", "25.29ms"],
    ]
    for row_data in tier_rows:
        row = tier.add_row().cells
        for idx, value in enumerate(row_data):
            set_cell_text(row[idx], value, size=9.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    add_paragraph(
        doc,
        "阶段耗时看，route 平均 4.74ms，retrieval 平均 12.42ms，LLM 平均 1.65ms；DB 平均 129.20ms 主要被一个 3082.02ms 的离群 SQL 查询拉高。排除这个离群点后，绝大多数查询的 DB 阶段在 0-4ms 左右。",
        size=10.2,
        space_after=10,
    )

    add_paragraph(doc, "5. 当前结论", style="Heading 1", size=14, bold=True)
    add_paragraph(
        doc,
        "当前 AI Assistant 是“受控 RAG + 确定性 SQL 生成”的架构：检索层负责补上下文，槽位绑定层负责把上下文变成可信条件，计划骨架层负责锁定查询形态，校验层负责拒绝不安全或不可信计划，SQL Builder 负责参数化查询，合成层负责把真实结果组织成前端可渲染的 Markdown 和表格。",
        size=10.4,
        space_after=6,
    )
    add_paragraph(
        doc,
        "从批次结果看，v5/v6 老批次稳定性高，v7 维持 90% 通过率，v8 因覆盖更细的槽位合同降到 80%。性能上，常规链路集中在 20-45ms，压力主要来自少数跨表或宽范围 DB 查询，而不是路由、检索或 LLM。下一阶段优先级应放在复合条件槽位边界、present/available 语义、证据子能力判定和慢 SQL 定位上。",
        size=10.4,
        space_after=8,
    )

    doc.save(OUT_DOCX)
    return OUT_DOCX, [arch_img, layer_img, hist_img]


if __name__ == "__main__":
    out_docx, imgs = build_docx()
    print(out_docx)
    print("\n".join(str(p) for p in imgs))
