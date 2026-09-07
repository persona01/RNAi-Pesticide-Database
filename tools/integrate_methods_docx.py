from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, RGBColor


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "generated_methods_sequence" / "rnai_ai_methods_sequence_requirements_complete.docx"
OUT = ROOT / "docs" / "generated_methods_sequence" / "rnai_ai_methods_sequence_integrated.docx"


APPENDIX_STARTS = (
    "补充：完整工具目录与模型参数核对",
    "需求逐项补强：按 methods写作需求 完整化",
)


def set_run_font(run, latin: str = "Calibri", east_asia: str = "Microsoft YaHei"):
    run.font.name = latin
    run._element.rPr.rFonts.set(qn("w:ascii"), latin)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), latin)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)


def insert_para_before(anchor, text: str, style: str | None = None):
    p = anchor.insert_paragraph_before()
    if style:
        p.style = style
    r = p.add_run(text)
    set_run_font(r)
    return p


def set_cell_text(cell, text: str, bold: bool = False):
    cell.text = ""
    p = cell.paragraphs[0]
    run = p.add_run(text)
    run.bold = bold
    set_run_font(run)
    if bold:
        run.font.color.rgb = RGBColor(11, 37, 69)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def set_cell_shading(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def insert_table_before(anchor, headers, rows, widths=None):
    doc = anchor._parent
    try:
        table = doc.add_table(rows=1, cols=len(headers))
    except TypeError:
        table = doc.add_table(rows=1, cols=len(headers), width=Inches(6.5))
    table.style = "Table Grid"
    table.autofit = False
    for i, h in enumerate(headers):
        set_cell_text(table.rows[0].cells[i], h, bold=True)
        set_cell_shading(table.rows[0].cells[i], "F2F4F7")
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            set_cell_text(cells[i], val)
    if widths:
        for tr in table.rows:
            for idx, width in enumerate(widths):
                tr.cells[idx].width = Inches(width)
    tbl_el = table._tbl
    tbl_el.getparent().remove(tbl_el)
    anchor._p.addprevious(tbl_el)
    return table


def remove_appendix_blocks(doc: Document):
    body = doc._body._element
    children = list(body)
    start_idx = None
    for i, child in enumerate(children):
        text = "".join(child.itertext()).strip()
        if any(text.startswith(s) for s in APPENDIX_STARTS):
            start_idx = i
            break
    if start_idx is not None:
        for child in children[start_idx:]:
            body.remove(child)


def find_heading(doc: Document, text: str):
    for p in doc.paragraphs:
        if p.text.strip() == text:
            return p
    raise ValueError(f"heading not found: {text}")


def add_integrated_content(doc: Document):
    sequence = find_heading(doc, "AI reader: PDF-to-record extraction pipeline")
    insert_para_before(sequence, "Field mapping, ambiguity handling, and safety constraints", "Heading 3")
    insert_para_before(
        sequence,
        "Compiler 将 Planner 输出的字段概念映射到字段注册表中的 canonical field concept、数据库列和适用表组。若字段别名、表组别名、枚举值或 value_from 依赖无法解析，系统不执行数据库查询，而是返回 rejected evidence。多义字段优先由字段角色和表组适用性约束消歧；实体、基因、枚举和参考文献值必须来自明确值或上游 value-search evidence，不能由模型直接伪造。",
    )
    insert_table_before(
        sequence,
        ["约束层", "规则", "写入 Methods 的要点"],
        [
            ["Router", "规则判断 answer/evidence/clarification_candidate；混合问题再由 workflow 拆分", "不是完全 LLM 路由；没有 current-page 输入；无独立 refusal route"],
            ["Planner", "只输出 Task 与 ToolIntent JSON，不允许 SQL、物理表名、列名、value_origin 或内部路径", "计划是结构化意图，不是可直接执行代码"],
            ["Compiler", "字段、表组、operator、limit、value_from、scope 均需注册表校验", "失败转 rejected evidence"],
            ["Gate", "拒绝非法工具、越权字段、导出式查询、重复调用、缺失依赖和超限 limit", "DATA_EXPORT_DISABLED 下行级查询最多 5 行"],
            ["Composer", "只接收 accepted evidence；没有 evidence 的 claim 应删除或降级为 limitation", "最终回答边界由证据决定"],
        ],
        widths=[1.0, 2.8, 2.6],
    )
    insert_para_before(sequence, "Complete assistant tool directory", "Heading 3")
    insert_table_before(
        sequence,
        ["工具类别", "工具", "用途"],
        [
            ["值规范化", "entity_value_search, gene_value_search, enum_value_search, reference_value_search", "把用户自由文本绑定到可执行数据库值或参考文献值"],
            ["行级检索", "rows_by_entity, rows_by_filters, text_field_search", "返回少量代表性记录或文本匹配证据"],
            ["计数与覆盖", "count_records, count_by_field_value, count_non_empty_field, count_distinct_values", "回答总量、条件计数和字段覆盖率"],
            ["分布与排名", "top_values, value_distribution, grouped_top_values", "生成常见靶基因、RNA 类型和类别内排名"],
            ["共现与比较", "field_pair_counts, field_tuple_counts, compare_count_between_scopes, compare_distribution_between_scopes", "支持跨物种、跨递送策略或多条件比较"],
            ["效应证据", "effect_numeric_extract, field_presence_summary, field_tuple_distribution", "提取 knockdown、mortality、LC50 等数值或存在性证据"],
        ],
        widths=[1.1, 2.8, 2.5],
    )
    insert_para_before(sequence, "EvidenceItem and traceability", "Heading 3")
    insert_para_before(
        sequence,
        "每个工具返回均封装为 EvidenceItem，字段包括 id、round、kind、evidence_role、status、tool、source_params、summary、facts、coverage.executed_tables、lineage.task_id、lineage.tool_call_id、source_evidence_ids、reason_code 和 elapsed_ms。该结构是 Results 中代表性运行案例的最小审计单元。",
    )

    model = find_heading(doc, "Model and runtime parameters")
    insert_para_before(model, "AI reader normalization and aggregation rules", "Heading 3")
    insert_table_before(
        model,
        ["步骤", "当前实现", "需在论文中谨慎表述"],
        [
            ["表格/图片/补充材料", "PDF 文本由 PyMuPDF 提取，扫描/图像页可尝试 OCR；未实现专门补充文件解析和多模态表格结构识别", "图片表格和 supplement-only 证据需列为 limitation"],
            ["JSON 与 provenance", "抽取提示按字段注册表生成 records JSON；窗口文本带 page header，但 raw record schema 未强制保存页码/窗口字段", "正式结果图需补充 record、page/window 和 reference provenance"],
            ["物种/基因标准化", "物种优先括号内拉丁名或二名法；基因用 norm table、括号基因符号和共享 gene index", "不应写成实时 NCBI 校验"],
            ["剂量/时间/RNA 类型", "剂量清洗字符但不做单位换算；duration 统一为 n days；dsRNA/siRNA/hpRNA/miRNA 有别名映射", "单位换算和复杂剂量解释需要人工复核"],
            ["序列派生字段", "当前 reader 不自动计算 GC content、RNA length、MFE 或 Centroid secondary-structure descriptor", "Sequence 分析需作为独立可复现后处理描述"],
            ["聚合拆分", "身份字段为 target_pest、target_gene、rna_type；处理条件冲突时保留多条记录", "合并规则应报告阈值和冲突字段"],
        ],
        widths=[1.25, 3.05, 2.1],
    )

    rep = find_heading(doc, "Representative assistant traces")
    insert_table_before(
        rep,
        ["Trace 类型", "已定位示例", "是否可正式入图"],
        [
            ["单物种规范化+统计", "V16-MT-004: beet armyworm -> Spodoptera exigua; count_records; top_values", "可用，但需导出完整 JSON、record IDs/reference"],
            ["单物种多指标", "V16-MT-001: Plutella xylostella count、top target genes、numeric effect evidence", "可用作候选 trace"],
            ["跨物种比较", "V16-MT-002: Plutella xylostella vs Tuta absoluta count 与 RNA type distribution", "可用作比较类 trace"],
            ["混合概念+数据库", "V16-MX-005: 解释 dsRNA/hpRNA 并分别统计记录数和常见 target gene", "可用作 mixed intent trace"],
        ],
        widths=[1.45, 3.55, 1.4],
    )
    insert_para_before(
        rep,
        "代表性 trace 应在 Results 中呈现，而不是 Methods 中呈现。每个 trace 至少应包含用户问题、router 判断、planner ToolIntent、compiler/gate 结果、工具调用、EvidenceItem、judge 覆盖判断、composer 输入和最终回答；缺少 record IDs、reference 或执行 JSON 的 trace 不建议作为正式图件。",
    )

    repro = find_heading(doc, "Reproducibility information")
    insert_table_before(
        repro,
        ["复现项", "当前可写信息", "待补信息"],
        [
            ["代码与数据", "Flask 后端、Quasar/Vue 前端、PostgreSQL/SQLite 数据文件和字段注册表", "仓库 URL、commit hash、release、license、数据下载地址"],
            ["模型调用", "DeepSeek/OpenAI-compatible chat completions；默认 deepseek-v4-flash；temperature 0.1", "正式 API 日期、top_p、max_tokens、context length、prompt version"],
            ["运行参数", "reader 默认 100 MB、120 页、20/day、2 concurrent；assistant V16 最多 4 轮", "线上环境变量快照和部署硬件"],
            ["序列后处理", "数据库字段含 RNA sequence、mRNA sequence、GC content、MFE、Centroid", "BLAST/RNAfold 或同类工具版本、命令、参数和输入序列来源"],
            ["测试", "aggregator 单元测试通过；部分测试因 httpx/psycopg 缺失未执行", "完整依赖环境中的 CI 结果"],
        ],
        widths=[1.15, 3.0, 2.25],
    )

    testing = find_heading(doc, "Testing and evaluation")
    insert_para_before(
        testing,
        "Results 中应把测试、评测和代表性案例作为结果呈现；Methods 中只描述系统如何运行。若暂未完成人工 gold standard，正文应避免使用 validated accuracy、high precision 或 comparable-to-human 等结论性措辞。",
    )


def main():
    doc = Document(SRC)
    remove_appendix_blocks(doc)
    add_integrated_content(doc)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()



