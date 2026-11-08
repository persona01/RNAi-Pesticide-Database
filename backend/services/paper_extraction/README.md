# paper_extraction

独立的论文提取链路。与旧的 `ai_article_search_*` / `ai_reader_pipeline` 没有任何 import 关系，可以并行运行，旧链路一行未改。

## 接入主链路

`bridge.py` 是主链路（`workers/ai_article_search_worker.py`）的数据抽取实现：

```
抽取: submit → bridge.extract_pdf() → service.extract()
入库: bridge.persist() → 结果转 ai-reader-entry-evidence → 编译 fact graph
      → 写 entries / evidence_variants / projections → 更新 submission 行
```

开关（部署级，进程启动时读取）：

```
PAPER_EXTRACTION_ENGINE=legacy            # 旧的分窗处理器（默认）
PAPER_EXTRACTION_ENGINE=paper_extraction  # 新链路
```

两种引擎写入同一套 Reader 表、同一个 public result 形状，所以工作台不需要改动。

## 流程

```
PDF
 ├─ document.py  每页文字 + 页图；按参考文献/致谢标题切掉后文；
 │               若切点之后还有 Figure/Table 图注，则保留该页图片
 ├─ fields.py    字段表：每个字段写哪一列、哪几张表允许它（唯一来源）
 ├─ prompt.py    系统提示词与输出格式（paper-extraction-prompt-v7）；
 │               字段清单由 fields.py 生成
 ├─ model.py     一次请求：整篇文字 + 页图；超时、max_tokens、用量
 ├─ validate.py  位置校验（锚点、数值、比较对象）；mixed 与 outcomes 格式；
 │               类别不匹配的字段在这里被丢弃
 ├─ assemble.py  八项身份合并；剂量并列、冲突保留；按类别投影数据库列
 ├─ service.py   组装成结果对象：display_columns / display_records / records / summary
 └─ bridge.py    主链路入口：抽取 + 入库，形状与旧链路一致
```

身份比较时，任何一方为空的字段不参与拆分——某条记录没写材料，不等于它是另一个实验。

## 字段归属

`fields.py` 是唯一来源：每个字段声明 `column`（写进哪一列）和 `tables`（哪几张表允许）。
提示词、校验、装配、审计脚本都从它读取，所以不会出现“提示词允许、校验放过、写进错表”。

类别专属的列只在对应类别里允许，例如 `transgenic_plant` 只属于 higs，`microbe` 只属于 migs，
`virus` 只属于 vigs。记录写了不属于自己类别的字段时，校验会丢弃它并记一条
`field_not_allowed_for_category`。没有 `category` 的记录只剩通用字段。

要新增列，只改 `fields.py`：在 `EVERY` 或 `ONLY[表名]` 里加一行。

## 输出

```
{
  "schema_version": "paper-extraction-result-v1",
  "prompt_version": "paper-extraction-prompt-v1",
  "document": {...},
  "display_columns": [..., "Mixed"],
  "display_records": [{"record": {...}, "mixed": "...", "positions": {...}, "issues": [...]}],
  "records": [...],
  "unattached": [...],
  "conflicts": [...],
  "summary": {...},
  "diagnostics": {...}
}
```

`Mixed` 是记录内的文本列，不进数据库列，也不参与记录身份。

## 用法

在 `backend/` 目录下：

```
# 只看文档结构，不调用模型
python -m services.paper_extraction.cli --papers 8 10 --dry-run

# 真正提取（需要 API key）
python -m services.paper_extraction.cli --papers 8 10 --output output/paper_extraction

# 只发文字，不发图片
python -m services.paper_extraction.cli --pdf some.pdf --no-images
```

环境变量：

| 变量 | 默认 | 用途 |
|---|---|---|
| `PAPER_EXTRACTION_API_KEY` | 回落到 `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` | 凭据 |
| `PAPER_EXTRACTION_MODEL` | `deepseek-flash` | 模型 |
| `PAPER_EXTRACTION_TIMEOUT` | 600 | 单次请求超时（秒） |
| `PAPER_EXTRACTION_MAX_TOKENS` | 32768 | 输出上限；该端点会把思考算进这个额度 |
| `PAPER_EXTRACTION_THINKING` | `disabled` | 设为 `enabled` 打开思考（更贵，引用更准） |

单次输出被截断时，服务会自动把论文按页一分为二、各发一次，再合并记录。

## 写库

`storage.to_entry_evidence(result)` 把结果转成存储契约；`storage.save(conn, submission_id, result)`
在调用方的连接上写入三张表。`Mixed` 不进数据库列，存在 `unprojected_fields` 里。
调用方负责提交或回滚——适配器自身不提交。

## 评分

```
python tools/paper_evaluation/score_paper_extraction.py \
  --results output/paper_extraction --papers 8 10 --judge \
  --out output/paper_extraction/scores.json
```

三项独立评分，各有各的分母，不合并成一个数：

| 分数 | 分母 | 判据 |
|---|---|---|
| 事实召回 | gold 事实数 | 每条 gold 事实能否在提取结果里找到 |
| 条目对应 | 提取出的记录数 | 每条记录是否对应论文里真实存在的条目（由模型判卷） |
| 溯源 | 带位置的数值数 | 位置解析、值出现在该页、行首列头在该页且距离合理 |

## 尚未完成

- 表格 gold（现有 gold 的 334 条事实没有一条出自表格或图注）；
- 把新链路接进上传路由（当前只能命令行跑）。
