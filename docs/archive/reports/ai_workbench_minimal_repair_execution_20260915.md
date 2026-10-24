# AI 工作台最小修复联调记录

范围：`ai_workbench_minimal_repair_plan.md`。本记录区分定向测试、真实 Reader、真实报告和图谱验收；未进行全套测试或科学效能基准。

## 环境与输入

- 用户启动 Docker 后，`rnai-postgres` 健康，`rnai-backend` 提供真实接口；前端为 `http://127.0.0.1:8100/#/ai-workbench`。
- 复用原有 PostgreSQL 数据：SIGS 1648、HIGS 359、MIGS 369、VIGS 127、Others 4974 条，共 7477 条。
- 运行一次已有迁移 `python scripts/maintenance/init_ai_workbench_schema.py`，退出码 0，建立工作台及报告表。
- 输入 `test/AI_reader_test/9.pdf`，SHA-256 `eaca0a75b36e1e5ae5dcf665f38da1761f66c9894df1ab6f4ab9c6fba683097a`。
- 真实 Reader 提交 #6：`done / completed`，22 个 entry、22 个 evidence variant，全部标记 `needs_review`。三次全文窗口处理完成，未复用合成结果。
- 工作台 `c2fd73a1-a96b-4d82-8b14-b88b49b777f9`，材料 `paper-9`，请求 `request-1`、`request-2`、`request-3`，使用规划原文三个请求。
- 数据库 DOI `10.1002/ps.7078` 命中 Others 行 3458–3466；3466 的记录为无显著存活效应，不能与阳性记录混同。

## 已复现和修复

1. Reader `done` 被工作台完成检查拒绝：在材料规范化处统一为 `completed`，实体就绪使用同一适配函数，保留结果版本校验，不依赖查询未返回的 stage。
2. SSE 请求 ID 和报告 ID 不同：V16 使用 `context.report_id`，SSE 仍使用独立的传输 request_id，保留 assembler 关联校验。
3. 公共案例 row_id 实际为 PostgreSQL text：外部仍校验正整数，查询参数转换为文本，避免 `text = smallint`。
4. 网关空正文、截断、非法 JSON：通过已有失败通道提供明确原因；不使用 reasoning_content、不增加重试层。生产参数真实 JSON 请求 HTTP 200、正常结束、可解析，未调整输出预算。
5. 真实 Reader 工具结果缺少快照哈希、结果版本不符：补齐 material_hashes，Reader material_version 使用保存的 result_version，执行层与报告层一致校验。
6. Reader 物理字段 `Target Gene` 与工具逻辑字段 `target_gene` 不匹配：复用现有 schema registry 映射，缺失字段继续显式报告。真实 NlthrS 值现可经执行器进入报告证据索引。
7. Reader 的剂量、时长、表型结果等常以字符串保存：报告模式从限定字段提取数值投影，投影仍关联原 evidence unit；自由备注和普通文本中的数字不投影。
8. 修正 Composer 的 `numeric_evidence_available`：除文本投影外，也识别 `effect_value`/`dose_value` 中的数字标量及结构化 `value`/`percentage`，避免已有提取结果被误报为“无数值证据”。这不是新增安全校验。

## 定向验证

| 注册组 | 结果 | 退出码 |
|---|---|---|
| workbench_core | 192 passed（R2/R3 与 row_id 修复） | 0 |
| workbench_stream | 29 passed | 0 |
| v16_llm_gateway | 10 passed，17 subtests passed | 0 |
| workbench_report + workbench_v16 + v16_report_compat | 194 passed；覆盖 7 个测试文件 | 0 |

数据库测试组未运行；没有改数据库存储语义。真实 PostgreSQL 连接、迁移和工作台读写通过本次联调核验。未运行全套测试。

## 真实报告验收进度

- 第一次真实前端报告 `17477192-15b8-4ce0-a93c-48d40d93a055`：失败，`REPORT_TOOL_FAILED`；继续定位到执行器与报告层的 Reader 版本定义冲突，已修复。该次失败保留为失败，不计入通过。
- 报告 `9d38cfdb-a3a7-4ba4-aa85-253edd73aee8`：完成但证据不足，没有验收阳性案例图链路。
- Docker 恢复后基于同一冻结工作区直接调用真实 SSE 报告流；未重跑 Reader 或重建工作区。报告 `3cbea5b7-d168-4e28-98a0-1be2920c53cd` 在 Composer 阶段以 `V16_COMPOSER_CONTRACT` 失败，原因是 `numeric claim unsupported by cited evidence; numeric answer sentence unsupported by cited evidence`。该次运行约 236 秒，Planner 重跑 4 轮、接受证据 1 项；报告未保存，因而没有可验收的报告 JSON/网络图。
- 报告失败后只在相关测试组复测；报告表只保存失败码，没有持久化 Composer 输入/输出或可恢复的阶段检查点。因此当前无法只用该次真实报告的原始 evidence packet 单独重放 Composer；再造一份报告会重新执行 Planner 和工具（但不会重跑 Reader/工作区准备）。未为了追求通过而绕过数值或引用校验。

### 当前数值校验的已知局限（本轮未新增拦截）

- `claim_validator._numeric_values_from_fact` 直接识别 JSON 数值；结构化事实仅识别 `value`/`percentage` 等数值键，普通字符串本身不参与校验。Reader 文本因此需要额外投影。
- `_report_numeric_projections` 的正则只捕获无符号数字：`-12.4%` 会成为 `12.4`；`10–20%` 会成为两个互不相关的数值 `10`、`20`。投影保存了原文元数据，但当前校验器不读取它来核对语义。
- `_supported` 只比较数值近似度（容差为 `max(0.05, |x|×0.5%)`），不比较单位、指标、方向或区间关系。例如文本事实中的 `10 days` 可能支持 `10%`，负值/区间端点也可能被错误表述成独立正数。
- `_numbers` 从回答中抽取裸数字，不理解数字属于实验值还是文件名、DOI、页码等标识。像材料名 `9.pdf` 中的 `9` 也可能被当成待验证的科学数值，造成误拒。
- Composer 的“无数值证据时不输出任何阿拉伯数字”提示范围过宽，可能连页码、文献编号、文件名也一并压制。以上是现有数据/语义校验的局限；本轮没有增加安全校验，也没有删除核心引用关联校验。

当前总体状态：Docker 引擎、PostgreSQL 与后端 API 可连通；R1–R4 及定向测试已完成，但真实三请求报告未通过 Composer，阳性案例图、来源点击和刷新恢复尚未验收，故不能标记整个修复规划完成。

人工抽查原文：第 3 页报告约 150 ng dsRNA 胸部注射，第 4 页报告三龄若虫 10 天内 85.6% 死亡率；第 1、5 页区分两个 dsRNA 片段对 I. dorsalis 的不同结果。不能把提取完成或数据库条目视为独立复现实验。

本轮浏览器沿用项目现有独立 Chromium/CDP 检查方式，无接口模拟。诊断脚本和原始联调输出位于本任务的本地可视化目录 `repair/`，未将其混入产品运行代码。
