# 工作流 A：CPR v2 / Fact Graph 交付契约

当前版本：`contract_version=2`，`graph_schema_version=fact-graph-2`。

2026-09-08 补完：同一次窗口提取读取 publication、experiment/arm、measurement 注释、作者陈述及原文定位；measurement 值直接继承最终 curated record，不再次生成。局部候选标签由服务端绑定最终 variant，未验证或冲突信息进入 unresolved。出版解析状态由已取得字段确定，不交给模型判断。重复窗口合并保留对照关联。

## 行为与范围

Reader 保留 `ai-reader-entry-evidence` 内部 envelope，公开接口继续由 `build_public_result()` 输出 `ai-reader-result`。原有 entry、variant、projection ID 与表格字段不变。新结果保存完整 CPR，包含字段来源、measurement、显式提供的 experiment/arm/publication/author claim。旧结果通过 adapter 补充事实结构，无需重新调用抽取模型。

旧抽取没有实验设计信息时，`experiments`、`arms` 留空。measurement 表示 registry 标记为 effect 的原始字段值，不能据此推断随机化、单位换算或因果结论。显式实验/处理臂/对照放入现有 condition payload，measurement 进入现有 outcome；沿用原谓词与业务 ID。节点名统一为 paper_entry、evidence_variant、database_record、rna_sequence；旧名称只在读取适配边界兼容。

事实发布入口仅为 Reader worker 和 DB row mapper。五张 RNAi 主表不接收 Reader projection 写入。`DB_RECORD_PROJECTS_VARIANT` 为保留谓词：当前没有可信的业务行到 Reader variant 关联，因此不会伪造此边。

## 冻结文件

- `backend/config/ai_reader_cpr_v2.schema.json`：兼容 v1 的 CPR envelope。
- `backend/config/source_locator.schema.json`：SourceLocator。
- `backend/config/fact_graph_v1.schema.json`：节点、边、来源、ObjectRef。
- `tests/fixtures/fact_graph/real_submission.input.json`：真实论文历史抽取结果。
- `tests/fixtures/fact_graph/real_submission.graph.json`：该结果在回放 submission 900001 下的完整 golden graph。
- `tests/fixtures/fact_graph/real_submission.PROVENANCE.md`：原始运行、PDF SHA、版本标签适配及局限。
- `tests/fixtures/fact_graph/interface_examples.json`：ObjectRef、canonical resolution 和五类 DB row fixtures。

真实 fixture 来自 DOI `10.3390/ijms23063267` 的历史模型运行；不是人工编造的抽取结果，也不是当前生产数据库成功 submission 的导出。当前生产数据库检查时仅有失败提交。测试在 PostgreSQL 隔离 schema 中回放真实结果并完成持久化、重新编译和回滚验证，结束时撤销整个测试 schema。

## 身份、实体与来源语义

Reader entry/variant 始终限定 submission。缺序列 entry 为 provisional；含 N 或其他歧义字符的序列不生成 canonical RNA。精确序列规范化为大写、去空白/连字符、U 转 T 后以 SHA256 建立 RNA 身份。DB row 使用真实 `row_id`，不使用展示 ID。

数字 Pest Taxonomy ID 产生 `taxon:ncbi_taxonomy:*`，表示按报告的命名空间标识归一，未执行外部数据库核验。缺失或歧义 taxon 保留 local unresolved。gene 只有显式 `status=verified`、命名空间、canonical ID、taxon scope 的映射才成为 canonical；同名但不同物种永不合并，存在多个 canonical 候选的别名保留 unresolved。旧 name-only normalization cache 不足以建立此映射。传入 resolver 的映射保存在 CPR 内，离线重建可复现。

SourceLocator 使用 `evidence_variant_id + logical_field` 绑定字段。旧 source_pages 只证明候选抽取窗口的页范围，故 `precision=page`、`locator_status=unverified`；不把每一页都说成已经人工核实的字段位置。owner quote 单独绑定 `owner_binding`，不能替代所有结果字段的证据。source_window 不持久化。缺来源保留事实并增加 `field_source_precision_limited`，状态为 `needs_review`。

`validation_status` 表示结构/来源审查状态，不等于生物学结论已证实。`review_flags` 是可累积原因。分类 `uncertain` 与质量状态独立。明确 owner mismatch 禁止 outcome edge；未核实的 owner mismatch 也保守停用 adapter measurement。多来源通过 edge-source 多对多保留。

`precision` 描述定位粒度，`locator_status` 描述定位是否核实，两者独立。`verified` 不证明论文结论本身。`external` 仅在共享定位 schema 中预留；Reader compiler 拒绝 external locator，外部检索、Agent、假设和计算预测不能通过此发布入口。

## 最小路径字段覆盖

| 路径模板 | 最少输入 | 输出与缺失处理 |
| --- | --- | --- |
| document → entry → variant | submission、document identity、entry_id、variant.entry_id | document SHA 缺失时 provisional 并标记；引用不一致拒绝 |
| variant → gene | Target Gene + entry gene 集合 | 没有 verified taxon-scoped mapping 时 unresolved_gene |
| variant → pest | Target Pest / Pest Taxonomy ID | 缺失或歧义 taxonomy 时 unresolved_taxon |
| variant → RNA | 精确 RNA sequence | 缺失或歧义时无 canonical RNA |
| variant → condition | registry 中已报告的非 effect 属性 | 没有属性时无 condition，不推断实验臂 |
| variant → outcome | registry effect 字段、variant ownership、field source IDs | owner mismatch 无 outcome；来源精度不足 needs_review |
| variant → source | field locator / owner-binding quote locator | 多来源全部保留；跨字段、跨文档来源引用拒绝 |
| record → gene / taxon | category、真实 row_id、registry 字段 | 来源为 database_row，precision=row |
| record → variant | 已核实的 row↔variant link | 当前没有这种 link，不生成保留谓词 |

所有 physical column 都从 `database_field_map_for_category()` 读取，包括 HIGS `Transgenic  Site` 的双空格。

## 存储与发布接口

`compile_reader_graph(result, submission_id=..., document_sha256=..., resolver=...)` 只编译并校验内存结果。`map_database_row(category, row, row_id=..., resolver=...)` 只映射现存行。两者输出同一 graph bundle。

`ensure_fact_graph_schema(conn)` 是幂等 PostgreSQL migration，由现有 Reader schema bootstrap 调用。表为 builds、publications、nodes、edges、sources、edge_sources、canonical_entities、entity_links。Reader 内部 JSON 存在 build 表，不进入公开 submission result。

`persist_fact_graph(conn, graph)` 使用 scope advisory transaction lock 与 savepoint 替换同一版本，最后更新 active publication pointer，不自行 commit。Reader worker 将公开结果、Reader 关系表与 graph 一起提交；失败时外层整体 rollback。函数自身写入失败也恢复旧图，调用者随后提交其他工作不会泄漏半套图。

Reader 幂等键为 `(submission_id, pipeline_version, policy_version, graph_schema_version)`；DB row 使用 `record:category:row_id` scope。不同版本保留历史，当前查询必须走 `load_published_graph()`，不能扫描所有 build 后混用。此读取函数使用单条 SQL 保证各集合来自同一个数据库快照。ObjectRef 携带 build_id，避免把历史引用误认为当前版本。

`rebuild_submission_graph(conn, submission_id, pipeline_version=..., policy_version=...)` 从已保存 CPR 重编译；不重新调用模型，不自行提交。历史数据若没有已保存 CPR，入口明确报错，不根据公开表格虚构来源。

## 使用与验证

离线重编译真实 fixture：

```text
python scripts/maintenance/rebuild_fact_graph.py --input tests/fixtures/fact_graph/real_submission.input.json --submission-id 900001 --output graph.json
```

发布已保存 submission 的重建图，或映射单行数据库事实：

```text
python scripts/maintenance/rebuild_fact_graph.py --stored --submission-id 17
python scripts/maintenance/rebuild_fact_graph.py --table higs --row-id 5
```

后两条使用配置数据库并提交 graph 变更；仅在有相应数据的环境执行。本次实现验收使用隔离 schema，没有发布到生产业务数据。

普通测试覆盖 CPR 兼容、多来源、同名跨物种、序列歧义、表格/图一致性、source 串绑拒绝、owner mismatch、纯编译幂等、公开信息隔离、事务回滚。`test_fact_graph_postgres.py` 需显式设置 `RUN_FACT_GRAPH_POSTGRES_TESTS=1`，使用真实 PostgreSQL，在随机 schema 内运行后整体 rollback。

## 本次验收记录（2026-09-07）

- 后端全套：`python -m pytest tests/backend -q`，313 passed、10 skipped、28 subtests passed。
- PostgreSQL 单独显式启用集成测试：6 passed。涵盖真实论文 CPR 的存取、离线重新编译、同版本幂等、同版本/新版本 SQL 中途失败回滚、版本发布切换、canonical 多来源保留、DB row mapper 持久化。
- 冻结 JSON schema、CPR、graph、五类 DB row fixture 与 ObjectRef 引用均通过校验。
- 离线 CLI 已实跑，golden graph 为 317 nodes、316 edges、302 SourceLocators；重复编译保持一致。
- Python 编译检查与本次修改的差异格式检查通过。

实现与隔离验收已完成。生产环境部署、生产 graph schema 实际初始化以及真实成功 submission 的线上发布未在本次执行；现有业务数据与用户原有未提交改动均保留。
