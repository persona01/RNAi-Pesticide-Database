from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "generated_methods_sequence"
DOCX_PATH = OUT_DIR / "rnai_ai_methods_sequence_draft.docx"
FIG_ASSISTANT = OUT_DIR / "figure_ai_assistant_workflow.png"
FIG_READER = OUT_DIR / "figure_ai_reader_workflow.png"


PALETTE = {
    "ink": "1E293B",
    "muted": "64748B",
    "line": "94A3B8",
    "llm": "DBEAFE",
    "llm_edge": "2563EB",
    "code": "E2E8F0",
    "code_edge": "475569",
    "db": "DCFCE7",
    "db_edge": "16A34A",
    "warn": "FEF3C7",
    "warn_edge": "D97706",
    "bg": "FFFFFF",
}


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textbbox((0, 0), trial, font=fnt)[2] <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_box(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    title: str,
    subtitle: str,
    fill: str,
    outline: str,
):
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle(xy, radius=18, fill=hex_rgb(fill), outline=hex_rgb(outline), width=3)
    title_font = font(25, bold=True)
    sub_font = font(19)
    cx = (x1 + x2) // 2
    title_lines = wrap_text(draw, title, title_font, x2 - x1 - 28)
    sub_lines = wrap_text(draw, subtitle, sub_font, x2 - x1 - 28)
    total_h = len(title_lines) * 30 + 8 + len(sub_lines) * 24
    y = y1 + ((y2 - y1) - total_h) // 2
    for line in title_lines:
        bbox = draw.textbbox((0, 0), line, font=title_font)
        draw.text((cx - (bbox[2] - bbox[0]) / 2, y), line, fill=hex_rgb(PALETTE["ink"]), font=title_font)
        y += 30
    y += 6
    for line in sub_lines:
        bbox = draw.textbbox((0, 0), line, font=sub_font)
        draw.text((cx - (bbox[2] - bbox[0]) / 2, y), line, fill=hex_rgb(PALETTE["muted"]), font=sub_font)
        y += 24


def draw_arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], color: str = "64748B"):
    draw.line((start, end), fill=hex_rgb(color), width=4)
    sx, sy = start
    ex, ey = end
    if abs(ex - sx) >= abs(ey - sy):
        direction = 1 if ex >= sx else -1
        pts = [(ex, ey), (ex - 15 * direction, ey - 9), (ex - 15 * direction, ey + 9)]
    else:
        direction = 1 if ey >= sy else -1
        pts = [(ex, ey), (ex - 9, ey - 15 * direction), (ex + 9, ey - 15 * direction)]
    draw.polygon(pts, fill=hex_rgb(color))


def draw_lane(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, color: str):
    fnt = font(18, bold=True)
    bbox = draw.textbbox((0, 0), text, font=fnt)
    draw.rounded_rectangle((x, y, x + bbox[2] + 26, y + 30), radius=15, fill=hex_rgb(color))
    draw.text((x + 13, y + 5), text, font=fnt, fill=hex_rgb(PALETTE["ink"]))


def make_assistant_figure():
    img = Image.new("RGB", (2300, 1260), hex_rgb(PALETTE["bg"]))
    draw = ImageDraw.Draw(img)
    title_font = font(34, bold=True)
    draw.text((80, 55), "Evidence-constrained AI assistant workflow", font=title_font, fill=hex_rgb(PALETTE["ink"]))
    draw.text(
        (80, 98),
        "LLM stages produce structured plans and prose; deterministic gates and read-only tools bind answers to database evidence.",
        font=font(22),
        fill=hex_rgb(PALETTE["muted"]),
    )
    draw_lane(draw, 80, 160, "Rule guard / deterministic code", PALETTE["code"])
    draw_lane(draw, 520, 160, "LLM JSON stages", PALETTE["llm"])
    draw_lane(draw, 850, 160, "Read-only database evidence", PALETTE["db"])

    boxes = {
        "User query": (80, 250, 330, 405, PALETTE["code"], PALETTE["code_edge"], "Question + session state"),
        "Router": (420, 250, 670, 405, PALETTE["code"], PALETTE["code_edge"], "answer / evidence / clarify"),
        "Planner": (760, 250, 1040, 405, PALETTE["llm"], PALETTE["llm_edge"], "ToolIntent JSON"),
        "Compiler": (1130, 250, 1410, 405, PALETTE["code"], PALETTE["code_edge"], "field and table concepts"),
        "Gate": (1500, 250, 1780, 405, PALETTE["warn"], PALETTE["warn_edge"], "schema, role, limit, dependency"),
        "DB tools": (1870, 250, 2200, 405, PALETTE["db"], PALETTE["db_edge"], "read-only query operators"),
        "EvidenceItem": (1870, 600, 2200, 755, PALETTE["db"], PALETTE["db_edge"], "facts, status, lineage"),
        "Judge": (1500, 600, 1780, 755, PALETTE["llm"], PALETTE["llm_edge"], "coverage only"),
        "Composer": (1130, 600, 1410, 755, PALETTE["llm"], PALETTE["llm_edge"], "accepted evidence only"),
        "Final answer": (720, 600, 1040, 755, PALETTE["code"], PALETTE["code_edge"], "claims + evidence boundary"),
    }
    for title, (x1, y1, x2, y2, fill, edge, subtitle) in boxes.items():
        draw_box(draw, (x1, y1, x2, y2), title, subtitle, fill, edge)

    order = ["User query", "Router", "Planner", "Compiler", "Gate", "DB tools"]
    for left, right in zip(order, order[1:]):
        lx1, ly1, lx2, ly2, *_ = boxes[left]
        rx1, ry1, rx2, ry2, *_ = boxes[right]
        draw_arrow(draw, (lx2, (ly1 + ly2) // 2), (rx1, (ry1 + ry2) // 2))
    draw_arrow(draw, (2035, 405), (2035, 600), PALETTE["db_edge"])
    draw_arrow(draw, (1870, 678), (1780, 678))
    draw_arrow(draw, (1500, 678), (1410, 678))
    draw_arrow(draw, (1130, 678), (1040, 678))
    draw_arrow(draw, (1640, 600), (1640, 405), PALETTE["warn_edge"])
    draw.text((1660, 494), "insufficient evidence -> additional round", font=font(18), fill=hex_rgb(PALETTE["muted"]))

    note = (
        "No final-answer free-form RAG: retrieval-like indexes are used for schema/entity/value grounding; "
        "answers are composed from EvidenceItem objects returned by controlled tools."
    )
    draw.rounded_rectangle((80, 930, 2200, 1105), radius=20, fill=hex_rgb("F8FAFC"), outline=hex_rgb("CBD5E1"), width=2)
    draw.text((110, 965), "Design constraint", font=font(25, bold=True), fill=hex_rgb(PALETTE["ink"]))
    for i, line in enumerate(wrap_text(draw, note, font(22), 2000)):
        draw.text((110, 1005 + i * 30), line, font=font(22), fill=hex_rgb(PALETTE["muted"]))
    img.save(FIG_ASSISTANT, dpi=(300, 300))


def make_reader_figure():
    img = Image.new("RGB", (2300, 1350), hex_rgb(PALETTE["bg"]))
    draw = ImageDraw.Draw(img)
    draw.text((80, 55), "AI reader workflow for literature-to-record extraction", font=font(34, bold=True), fill=hex_rgb(PALETTE["ink"]))
    draw.text(
        (80, 98),
        "The pipeline converts PDF pages into auditable candidate records, preserving limitations for manual review.",
        font=font(22),
        fill=hex_rgb(PALETTE["muted"]),
    )
    draw_lane(draw, 80, 160, "Validation and deterministic preprocessing", PALETTE["code"])
    draw_lane(draw, 680, 160, "LLM classification / extraction", PALETTE["llm"])
    draw_lane(draw, 1220, 160, "Normalization and persistence", PALETTE["db"])

    boxes = {
        "PDF upload": (80, 260, 360, 415, PALETTE["code"], PALETTE["code_edge"], "session, size, pages"),
        "Task queue": (450, 260, 730, 415, PALETTE["code"], PALETTE["code_edge"], "status, retry, cancel"),
        "PDF parser": (820, 260, 1100, 415, PALETTE["code"], PALETTE["code_edge"], "PyMuPDF + optional OCR"),
        "Classifier": (1190, 260, 1500, 415, PALETTE["llm"], PALETTE["llm_edge"], "relevance + strategy"),
        "Evidence windows": (1590, 260, 1900, 415, PALETTE["code"], PALETTE["code_edge"], "scored pages + context"),
        "Extractor": (1990, 260, 2220, 415, PALETTE["llm"], PALETTE["llm_edge"], "category-specific JSON"),
        "Normalizer": (1990, 650, 2220, 805, PALETTE["db"], PALETTE["db_edge"], "species, gene, stage, RNA type"),
        "Aggregator": (1590, 650, 1900, 805, PALETTE["db"], PALETTE["db_edge"], "merge or split records"),
        "Candidate records": (1190, 650, 1500, 805, PALETTE["db"], PALETTE["db_edge"], "raw + normalized views"),
        "Manual review": (820, 650, 1100, 805, PALETTE["warn"], PALETTE["warn_edge"], "limitations and conflicts"),
    }
    for title, (x1, y1, x2, y2, fill, edge, subtitle) in boxes.items():
        draw_box(draw, (x1, y1, x2, y2), title, subtitle, fill, edge)

    order = ["PDF upload", "Task queue", "PDF parser", "Classifier", "Evidence windows", "Extractor"]
    for left, right in zip(order, order[1:]):
        lx1, ly1, lx2, ly2, *_ = boxes[left]
        rx1, ry1, rx2, ry2, *_ = boxes[right]
        draw_arrow(draw, (lx2, (ly1 + ly2) // 2), (rx1, (ry1 + ry2) // 2))
    draw_arrow(draw, (2105, 415), (2105, 650), PALETTE["llm_edge"])
    draw_arrow(draw, (1990, 728), (1900, 728))
    draw_arrow(draw, (1590, 728), (1500, 728))
    draw_arrow(draw, (1190, 728), (1100, 728), PALETTE["warn_edge"])

    note = (
        "Evidence scoring uses RNAi, dsRNA/siRNA, target gene, knockdown, mortality, dose, delivery, "
        "feeding, spray, transgenic, vector, table, figure, and supplementary signals. Missing OCR, "
        "image-only tables, or unsupported supplementary files are reported as limitations."
    )
    draw.rounded_rectangle((80, 980, 2220, 1190), radius=20, fill=hex_rgb("F8FAFC"), outline=hex_rgb("CBD5E1"), width=2)
    draw.text((110, 1015), "Evidence-window rationale", font=font(25, bold=True), fill=hex_rgb(PALETTE["ink"]))
    for i, line in enumerate(wrap_text(draw, note, font(22), 2020)):
        draw.text((110, 1055 + i * 30), line, font=font(22), fill=hex_rgb(PALETTE["muted"]))
    img.save(FIG_READER, dpi=(300, 300))


def set_cell_shading(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_text(cell, text: str, bold: bool = False, color: str = "000000"):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run(text)
    run.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    set_run_font(run, "Calibri", "Microsoft YaHei")


def set_run_font(run, latin: str = "Calibri", east_asia: str = "Microsoft YaHei"):
    run.font.name = latin
    run._element.rPr.rFonts.set(qn("w:ascii"), latin)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), latin)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)


def configure_doc(doc: Document):
    section = doc.sections[0]
    section.top_margin = Inches(1.0)
    section.bottom_margin = Inches(1.0)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    for name, size, color, before, after in [
        ("Heading 1", 16, "2E74B5", 16, 8),
        ("Heading 2", 13, "2E74B5", 12, 6),
        ("Heading 3", 12, "1F4D78", 8, 4),
    ]:
        style = styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)


def add_title(doc: Document):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(3)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run("RNAi 农药数据库 AI assistant 与 AI reader 的 Methods 和 Sequence 草案")
    r.font.size = Pt(22)
    r.font.color.rgb = RGBColor.from_string("0B2545")
    r.bold = True
    set_run_font(r)

    p = doc.add_paragraph()
    r = p.add_run("根据 methods 写作需求与两篇 AI+文献抽取/数据库论文写法整理")
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor.from_string("64748B")
    set_run_font(r)


def add_para(doc: Document, text: str, style: str | None = None):
    p = doc.add_paragraph(style=style)
    for part in text.split("\n"):
        if p.runs:
            p.add_run().add_break()
        r = p.add_run(part)
        set_run_font(r)
    return p


def add_bullets(doc: Document, items: list[str]):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        r = p.add_run(item)
        set_run_font(r)


def add_numbered(doc: Document, items: list[str]):
    for item in items:
        p = doc.add_paragraph(style="List Number")
        r = p.add_run(item)
        set_run_font(r)


def add_table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.autofit = False
    for i, header in enumerate(headers):
        set_cell_shading(table.rows[0].cells[i], "F2F4F7")
        set_cell_text(table.rows[0].cells[i], header, bold=True, color="0B2545")
    for row_data in rows:
        row = table.add_row()
        for i, value in enumerate(row_data):
            cell = row.cells[i]
            set_cell_text(cell, value)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    if widths:
        for row in table.rows:
            for idx, width in enumerate(widths):
                row.cells[idx].width = Inches(width)
    doc.add_paragraph()
    return table


def add_caption(doc: Document, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run(text)
    r.italic = True
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor.from_string("475569")
    set_run_font(r)


def build_doc():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    make_assistant_figure()
    make_reader_figure()

    doc = Document()
    configure_doc(doc)
    add_title(doc)

    doc.add_heading("写作边界与参考写法", level=1)
    add_para(
        doc,
        "本文将 methods 写作需求中的系统架构、AI assistant 工作流、AI reader 技术细节和模型参数信息归入 Methods；"
        "将测试与评测结果、可复现信息和代表性运行案例归入 Results 或 Supplementary Results。这样的分界与参考论文的写法一致："
        "CATDA 先在 Methods 中说明语料获取、预处理、图谱构建、Agent 与导出机制，再在 Results 中报告 F1、速度和案例；"
        "D2Cell 先以图示给出 information collection、LLM extraction 和 application 三段管线，再在 STAR Methods 中展开 NER、RE、EN、模型与资源可用性。"
    )
    add_table(
        doc,
        ["参考写法", "可迁移到本文的结构", "本文采用的对应写法"],
        [
            ["CATDA", "长上下文文献抽取 -> 图谱/表格 -> Agent 查询；强调 provenance 和手工验证", "AI reader 产生候选记录；AI assistant 只基于 EvidenceItem 作答"],
            ["D2Cell", "将复杂抽取拆成 NER、RE、EN；流程图先行，Methods 后写模型和资源", "将 PDF 解析、分类、证据窗口、抽取、规范化、聚合拆开描述"],
            ["两篇共同点", "Methods 写输入、模块、输出、约束；Results 写准确率、运行时间和案例", "不在 Methods 中声称准确回答或高精度抽取，除非有人工金标准评测"],
        ],
        widths=[1.45, 2.6, 2.35],
    )

    doc.add_heading("Methods", level=1)
    doc.add_heading("System scope and database representation", level=2)
    add_para(
        doc,
        "本研究构建面向 RNA 干扰农药文献和实验记录的结构化数据库，并在其上实现两个大语言模型辅助模块。"
        "AI assistant 面向已有数据库记录提供自然语言检索、统计、比较和证据约束回答；AI reader 面向新上传论文 PDF，"
        "生成可人工复核的候选入库记录。两者共享同一字段注册表，因此文献抽取输出字段与自然语言查询字段保持一致。"
    )
    add_para(
        doc,
        "数据库将 RNAi 农药记录按递送策略划分为 SIGS、HIGS、MIGS、VIGS 和 Others 五个表组。"
        "公共字段描述靶标害虫、害虫目、发育阶段、靶标基因、RNA 类型、RNA 序列、mRNA 序列、RNA 长度、GC content、二级结构、"
        "敲低效率、相对 mRNA 水平、表型结果、表型效能、实验环境、处理时长和参考文献；类别特异字段描述喷洒材料、转基因植物、"
        "微生物、病毒载体、剂量、施用方法和 accession 等递送变量。"
    )
    add_para(
        doc,
        "字段注册表定义字段概念、数据库列、别名、枚举值、字段角色和适用表组。该注册表是两个 AI 模块的共同语义边界："
        "模型可以生成字段概念和工具意图，但不能直接生成任意 SQL、任意列名或不存在的表组。"
    )

    doc.add_heading("AI assistant: evidence-constrained database question answering", level=2)
    add_para(
        doc,
        "当前生产运行时为 EvidenceWorkflowV16。该 assistant 不是将文档 chunk 检索结果直接拼入提示词并自由回答的 RAG 系统；"
        "其最终答案也不允许基于模型自身记忆。系统使用字段目录、实体索引、基因索引和值规范化索引辅助规划和消歧，"
        "但数据库事实必须来自后端只读工具返回的 EvidenceItem。"
    )
    add_table(
        doc,
        ["模块", "实现方式", "输入", "输出或失败条件"],
        [
            ["Router", "确定性规则守卫，识别概念回答、数据库证据查询和澄清候选", "用户问题、会话约束", "route、confidence、answer/evidence parts；空问题转澄清候选"],
            ["Planner", "LLM JSON 阶段，temperature=0.1，输出受 Pydantic contract 校验", "问题、字段目录、工具卡、会话证据摘要", "Task 和 ToolIntent；非法 schema 触发 planner contract failure"],
            ["Compiler", "确定性代码，将 ToolIntent 转成 ToolCall", "规范化后的工具意图、字段/表组目录", "ToolCall 或 rejected evidence"],
            ["Gate", "确定性安全层", "ToolCall、已完成证据、用户约束、重复指纹", "allowed/rejected；拒绝非法工具、字段、表组、scope、operator、limit、依赖和重复调用"],
            ["Executor", "只读数据库工具执行器", "通过 gate 的 ToolCall", "content/empty/tool_error EvidenceItem"],
            ["Judge", "LLM 或规则覆盖判断阶段，只判断证据是否足够", "用户任务和 EvidenceItem 摘要", "accepted/rejected evidence ids、missing question parts"],
            ["Composer", "LLM JSON 阶段，只接收 accepted evidence", "证据摘要、限制和任务覆盖状态", "最终 answer、claims、limitations；无 accepted evidence 时不应生成事实回答"],
        ],
        widths=[0.95, 1.8, 1.65, 2.0],
    )
    add_para(
        doc,
        "工具目录包含实体和值规范化工具、行检索工具、计数工具、分布和排名工具、字段共现工具、跨作用域比较工具以及效应数值抽取工具。"
        "代表性工具包括 entity_value_search、gene_value_search、enum_value_search、reference_value_search、rows_by_filters、"
        "count_records、top_values、value_distribution、field_pair_counts、compare_count_between_scopes、compare_distribution_between_scopes 和 effect_numeric_extract。"
    )
    add_para(
        doc,
        "EvidenceItem 是 assistant 的基本证据单元，记录 evidence id、round、kind、status、tool、source_params、summary、facts、executed_tables、"
        "lineage、reason_code 和 elapsed_ms。最终回答中的 claim 应引用 accepted EvidenceItem，而不是引用模型中间推理或未执行计划。"
    )

    doc.add_picture(str(FIG_ASSISTANT), width=Inches(6.5))
    add_caption(doc, "Figure 1. AI assistant 的证据约束型工具调用架构。LLM 负责规划、覆盖判断和语言组织；确定性代码负责编译、闸门校验和只读工具执行。")

    doc.add_heading("AI reader: PDF-to-record extraction pipeline", level=2)
    add_para(
        doc,
        "AI reader 通过异步任务处理上传论文。上传接口校验会话、文件扩展名、PDF 文件签名、文件大小、页数、每日配额和并发任务数；"
        "通过校验的文件写入上传目录并创建任务。后台 worker 领取任务后依次执行 PDF 解析、相关性分类、证据窗口构建、结构化抽取、规范化、聚合和持久化。"
    )
    add_para(
        doc,
        "PDF 解析使用 PyMuPDF 按页提取文本，并对扫描页或图像密集页尝试 OCR。OCR 依赖 pytesseract 和 PIL 是否可用；"
        "若 PDF 无可读文本，任务失败并返回错误。当前实现不专门解析补充材料文件，也不对复杂图片表格做多模态结构识别；"
        "这些情况应在论文中作为 limitation 报告。"
    )
    add_para(
        doc,
        "分类阶段从首页、摘要/结论页和高证据页面中选择最多 8 页作为分类上下文。分类输出为 is_relevant、category 和 reasoning；"
        "category 限定为 sigs、higs、migs、vigs 或 others，非法类别回退为 others。不相关论文不进入抽取阶段。"
    )
    add_para(
        doc,
        "证据窗口构建为每页计算 evidence_score。RNAi、rna interference、dsRNA、siRNA、silencing、knockdown、target gene、target pest、mortality、phenotype、"
        "LC50、dosage、concentration、delivery、feeding、spray、transgenic 和 vector 等词各加 2 分；abstract、methods、results、discussion、conclusion 等章节词加 1 分；"
        "table、figure 和 supplementary 等图表词加 2 分；类别特异词同样加 2 分。分数不低于 3 的页面被视为高证据页，并保留前后 1 页上下文，"
        "单个窗口最多 6 页；若没有高证据页，回退为最多 8 页的连续窗口。"
    )
    add_para(
        doc,
        "结构化抽取提示由字段注册表动态生成，包含公共字段和当前类别特异字段。模型被要求返回 JSON 对象 records，"
        "无证据字段为 null，且不得创造未出现在窗口中的值。抽取结果经规范化器统一物种名、靶标基因、发育阶段、处理时长、剂量、效能标签和 RNA 类型。"
        "聚合器使用 Target Pest、Target Gene 和 RNA Type 作为记录身份；若剂量、处理时长、发育阶段、递送材料、表型或效能冲突，则保留为多条记录。"
    )
    doc.add_picture(str(FIG_READER), width=Inches(6.5))
    add_caption(doc, "Figure 2. AI reader 的论文 PDF 到候选记录抽取架构。该流程将模型输出置于证据窗口、字段注册表、规范化器和聚合规则约束之下。")

    doc.add_heading("Model and runtime parameters", level=2)
    add_table(
        doc,
        ["项目", "当前实现中可报告的信息", "论文中应补充或核对的信息"],
        [
            ["模型", "默认 DEEPSEEK_MODEL=deepseek-v4-flash；assistant 和 reader 均通过 DeepSeek/OpenAI-compatible chat completions 调用", "正式 API 日期、是否更换模型、各阶段是否使用同一模型"],
            ["输出控制", "assistant 与 reader 均优先使用 JSON object response_format；planner/composer/judge 输出由 Pydantic 或 JSON schema 校验", "正式 prompt 版本和是否随补充材料公开"],
            ["温度", "temperature=0.1", "如生产环境覆盖默认值，需记录实际值"],
            ["超时与重试", "assistant V16 LLM timeout 默认 90 s，retries=2；reader timeout 默认 300 s，应用层最多 3 次重试", "部署环境中的实际超时、并发和失败率"],
            ["上传限制", "AI reader 默认最大 100 MB、120 页；每日 20 个任务、并发 2 个任务", "线上服务是否覆盖这些环境变量"],
            ["工作流限制", "assistant V16 默认最多 4 轮，每轮最多批处理 6 个 intent，工具 limit 1-200", "正式评测时使用的配置快照"],
        ],
        widths=[1.1, 3.0, 2.3],
    )

    doc.add_heading("Sequence", level=1)
    add_para(
        doc,
        "本文中的 Sequence 指系统运行时序，而不是 RNA 序列分析流程。RNA sequence、mRNA sequence、RNA length、GC content、MFE secondary structure 和 centroid secondary structure "
        "作为数据库字段在 Methods 的数据模型部分描述；若论文要单独报告序列计算，应另设 sequence analysis subsection，并补充计算工具版本与参数。"
    )
    doc.add_heading("AI assistant sequence", level=2)
    add_numbered(
        doc,
        [
            "用户在前端提交自然语言问题，后端生成 request_id 并读取 session state。",
            "Router 用规则判断问题是否为概念回答、数据库证据查询或澄清候选。",
            "Planner 在字段目录、工具卡和已有证据摘要约束下生成 Task 与 ToolIntent JSON。",
            "Compiler 将 ToolIntent 转换为规范 ToolCall，并将无法编译的意图转为 rejected evidence。",
            "Gate 校验工具名、参数结构、表组、字段概念、字段角色、operator、limit、依赖证据和重复调用。",
            "Executor 仅执行通过 gate 的只读数据库工具，并返回 EvidenceItem。",
            "Judge 评估 EvidenceItem 是否覆盖每个 Task；证据不足时可进入下一轮规划、澄清或不足返回。",
            "Composer 仅基于 accepted answer evidence 生成最终回答、证据引用、限制说明和后续问题。",
            "SSE 接口向前端发送状态、工具进度、文本增量和最终 result/error。"
        ],
    )
    add_para(
        doc,
        "ToolIntent 示例：",
    )
    p = doc.add_paragraph()
    p.style = doc.styles["Normal"]
    code = (
        '{\n'
        '  "id": "t1",\n'
        '  "task_id": "task1",\n'
        '  "tool": "rows_by_filters",\n'
        '  "argument_intent": {\n'
        '    "table_group": "spray_induced_records",\n'
        '    "scope": [\n'
        '      {"field_concept": "target_pest", "operator": "eq", "value": "Helicoverpa armigera"},\n'
        '      {"field_concept": "rnai_efficiency_on_phenotype", "operator": "eq", "value": "High"}\n'
        '    ],\n'
        '    "field_concepts": ["target_gene", "rna_length", "dosage", "delivery_material"],\n'
        '    "limit": 20\n'
        '  }\n'
        '}'
    )
    r = p.add_run(code)
    r.font.name = "Consolas"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
    r.font.size = Pt(9)

    doc.add_heading("AI reader sequence", level=2)
    add_numbered(
        doc,
        [
            "用户上传 PDF，上传接口校验会话、文件类型、文件签名、文件大小、页数、任务配额和并发限制。",
            "系统创建排队任务，写入状态、阶段、进度、重试次数、错误字段和文件散列。",
            "后台 worker 领取任务并调用 PDF parser 按页提取文本，必要时尝试 OCR。",
            "Classifier 使用最多 8 页分类文本判断论文是否相关，并输出五类策略之一。",
            "页面评分器按 RNAi、递送、剂量、效应、图表和类别特异信号构建证据窗口。",
            "Extractor 对每个窗口调用 LLM，按字段注册表返回类别特异 JSON records。",
            "Evidence-first pipeline 将候选记录转换为带证据和版本信息的观察、处理臂及数据库投影。",
            "Curation groups 基于实验身份、处理条件和证据关系合并或拆分记录；presentation 层按类别字段白名单输出。",
            "系统保存原始候选、证据图、投影来源、分类理由、警告和错误报告，供前端展示和人工复核。"
        ],
    )

    doc.add_heading("Results sections to place outside Methods", level=1)
    doc.add_heading("Testing and evaluation", level=2)
    add_para(
        doc,
        "正式论文结果部分应建立人工 gold standard，而不应只报告单元测试。AI reader 建议至少包括：文献相关性分类准确率、策略类别准确率、字段级 precision/recall/F1、"
        "record-level exact match、hallucinated field rate、missing field rate、normalization accuracy、去重/合并准确率和 time per paper。"
        "AI assistant 建议建立 50-100 个标准问答，覆盖概念问题、单实体检索、聚合统计、条件筛选、跨表比较、空结果、超范围拒答和歧义实体。"
    )
    add_table(
        doc,
        ["当前本地检查", "结果", "解释"],
        [
            ["test_ai_reader_contract", "以当前测试报告为准", "验证条目身份、证据变体、多基因owner绑定、三级Gate和展示白名单。"],
            ["test_ai_article_search_processor", "未完成", "当前 bundled Python 缺少 httpx，无法导入 reader LLM client。"],
            ["test_ai_reader_presenter", "通过", "验证类别投影、展示白名单和控制条件边界。"],
            ["test_v16_*", "未完成", "当前 bundled Python 缺少 psycopg，无法导入数据库依赖。"],
            ["既有 V16-MT-004 运行报告", "1/1 passed", "2026-06-18 真实 LLM trace：entity_value_search -> count_records -> top_values。"],
        ],
        widths=[2.0, 1.25, 3.15],
    )
    add_para(
        doc,
        "因此，当前可保守表述为：系统提供 evidence-constrained database querying interface 和 PDF-to-candidate-record extraction pipeline；"
        "若未完成 gold standard 评测，不应写成 AI assistant accurately answers RNA pesticide questions 或 AI reader extracts records with validated high accuracy。"
    )

    doc.add_heading("Reproducibility information", level=2)
    add_bullets(
        doc,
        [
            "代码仓库、公开状态、commit hash、release version 和许可证需要在正式投稿前补齐。",
            "后端为 Python Flask 服务，前端为 Quasar/Vue；数据库服务使用 PostgreSQL，仓库中另有 rnai.db 和 rnai_compact.sql 等本地数据文件。",
            "关键依赖包括 Flask、pandas、rapidfuzz、httpx、psycopg、PyMuPDF、openai、pydantic、pypdf、Pillow 和 pytesseract。",
            "需要记录 Python、Node、PostgreSQL、BLAST、二级结构预测工具、数据库版本、索引构建日期、在线访问地址、数据下载格式和 API 开放状态。",
            "正式复现命令建议包括：生成 assistant contract schema、运行 unittest、运行 V16 evidence smoke runner、运行 pnpm test/lint/build。"
        ],
    )

    doc.add_heading("Representative assistant traces", level=2)
    add_para(
        doc,
        "可展示 trace 应包含用户问题、router 判断、planner 输出、ToolIntent、compiler 映射、gate 信息、实际工具调用、工具返回、EvidenceItem、judge 判断、composer 输入和最终回答。"
        "仓库中已有一个可引用的真实 V16 trace："
    )
    add_table(
        doc,
        ["Trace 字段", "V16-MT-004 示例"],
        [
            ["用户问题", "For beet armyworm, find the canonical species, count records, and list common target genes."],
            ["Router", "route=evidence；reason=high_confidence_database_evidence_action；confidence=high"],
            ["工具序列", "entity_value_search -> count_records -> top_values"],
            ["证据结果", "canonical species=Spodoptera exigua；total records=178；top genes include EcR, SeCHY2, SeTH 等"],
            ["最终回答", "报告 Spodoptera exigua 的总记录数、各表计数和常见靶基因，并附数据库证据来源。"],
        ],
        widths=[1.35, 5.05],
    )
    add_para(
        doc,
        "建议在 Results 或 Supplementary Figure 中再补充三类 trace：单物种检索、条件筛选或跨表比较、空结果/超范围拒答。"
        "每个 trace 应给出数据库记录 ID 或 reference；若无法追溯到记录 ID，不应作为正式结果图展示。"
    )

    doc.add_heading("Source files used for this draft", level=1)
    add_bullets(
        doc,
        [
            "methods写作需求.docx：确定 Methods 与 Results 的分界和必须补充的信息项。",
            "CATDA 论文：参考长上下文文献抽取、知识图谱、agent 查询、验证指标和 Methods 组织方式。",
            "D2Cell 论文：参考 LLM 文献抽取管线图、NER/RE/EN 拆分、STAR Methods 和资源可用性写法。",
            "backend/services/v16/*：核对 AI assistant 当前 EvidenceWorkflowV16、工具目录、合同、gate、judge 和 composer。",
            "backend/services/ai_article_search_*：核对 AI reader 的 PDF 解析、分类、证据窗口、抽取、规范化和聚合实现。",
            "docs/query_test/*：核对 V16 标准问答集合与代表性真实 trace。"
        ],
    )

    doc.save(DOCX_PATH)
    return DOCX_PATH


if __name__ == "__main__":
    print(build_doc())
