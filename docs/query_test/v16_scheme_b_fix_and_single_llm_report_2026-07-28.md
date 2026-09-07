# V16 方案 B 修复与单次 LLM 核验报告

日期：2026-07-28

## 1. 执行边界

- 已完成既定的五项链路修复。
- 修复后仅发起 1 个真实 LLM 用例（`V16-SB-001`），未重试、未追加第二个用例。
- 该请求内部按 V16 工作流运行了 2 轮 Planner–Compiler–Executor–Judge；这是同一用户问题的一次请求，不是两次测试。
- 原始测试输入：`docs/query_test/v16_scheme_b_single_llm_case.json`
- 原始完整结果：`docs/query_test/v16_scheme_b_single_llm_result.json`
- 流式事件记录：`docs/query_test/v16_scheme_b_single_llm_result.json.jsonl`

## 2. 已完成的修复

### 2.1 Compiler 语义来源不再在执行后丢失

- 新增结构化 `SemanticProvenance`，记录所属 Task、operation、字段选择模式、原始字段/语义域、解析后字段、有效筛选条件和表范围。
- Compiler 输出的 provenance 传入 Executor，写入 Evidence lineage，并继续投影给 Judge 和 Composer。
- 严格模式下，无 provenance 的历史证据不再自动恢复为当前问题的可靠证据。

验证状态：通过非 LLM 回归；真实单例中，成功执行的 `count_records` 和 `rows_by_entity` 均携带完整 provenance。

### 2.2 多任务字段绑定改为 Task 局部校验

- Compiler 不再只检查字段是否出现在完整用户问题中。
- 显式字段 mention 必须同时属于当前 Task 的子问题，跨 Task 借用字段会被拒绝。

验证状态：通过非 LLM 回归。真实单例正确拆分为两个独立 Task，没有把 `phenotypic_result` 绑定到物种计数 Task。

### 2.3 合并筛选信息通道并检测冲突

- `argument_intent.scope/scopes` 与 `semantic.common_scope` 在编译阶段统一合并、去重。
- 对同一字段互相冲突的等值条件直接拒绝。
- Planner 未经用户原文或既有证据支持而注入的筛选值不再被静默接受。

验证状态：通过非 LLM 回归。真实单例中的两个物种筛选分别保持在对应 Task 内，没有形成 `A AND B`。

### 2.4 区分越界空页与数据库无匹配

- `total_count = 0` 才表示无匹配。
- `returned_count = 0` 且 `total_count > 0` 表示 `page_out_of_range`。
- Evidence projection 现在保留 `returned_count`、`total_count`、`offset`、分页截断和投影截断状态；`sampled` 不再固定为 `false`。

验证状态：通过非 LLM 回归。

### 2.5 默认启用 LLM Judge

- `V16_JUDGE_COVERAGE_ENABLED` 默认值及示例环境配置均改为 `true`。
- 当前运行容器内已确认该配置为 `True`。
- Judge 输入现在包含 provenance、实际执行表和证据来源，并要求核对 Task、实体、字段和筛选范围。
- 确定性 coverage 检查作为 LLM Judge 之后的硬约束保留，不再以 synthetic judge 作为默认路径。

验证状态：配置与非 LLM 回归通过；真实单例确认实际调用了 LLM Judge。

## 3. 非 LLM 回归结果

- 针对性回归：155 passed，另有 6 个子测试通过。
- 完整后端回归：439 passed，另有 43 个子测试通过。
- 单例输入契约 dry-run：1/1 通过。

这些结果说明五项契约修复在已有确定性测试覆盖范围内没有引入已知回归，但不能替代真实 LLM 链路核验。

## 4. 唯一一次真实 LLM 核验

### 4.1 用例

`V16-SB-001`

> For Plutella xylostella, report the recorded phenotypic outcomes; separately, how many records are there for Spodoptera exigua?

预期：分别返回 `Plutella xylostella` 的表型结果，以及 `Spodoptera exigua` 的记录总数。

### 4.2 结果摘要

- 最终状态：`correction`
- 用例结果：未通过
- 失败分类：`compiler_failure`
- 路由：正确进入 evidence workflow
- 多任务拆分：正确，两个 Task 均被创建
- 数据库工具实际执行：`count_records`、`rows_by_entity`
- 工作流总墙钟时间：126.23 s
- V16 记录的阶段总耗时：101.18 s
- LLM provider 累计耗时：105.63 s
- 未执行 Composer，因为工作流在 correction 终止

### 4.3 已得到的正确数据库证据

系统已经正确检索到 `Spodoptera exigua` 共 178 条记录：

- SIGS：15
- HIGS：2
- MIGS：18
- VIGS：1
- Others：142

该计数证据具有正确的 Task 绑定、`target_pest = Spodoptera exigua` 筛选、五张实际执行表及 semantic provenance。因此本次失败不是 PostgreSQL 查询失败，也不是分页上限被误当成总数。

### 4.4 最终未能回答的直接原因

#### 残留问题 A：Compiler 将相容的双重字段表达判为冲突

Planner 对表型子任务同时给出：

- `semantic.field_scope.mode = semantic_domain`
- `domains = ["organism_outcome"]`
- 工具参数 `field_concept/field_concepts = phenotypic_result`

`phenotypic_result` 本身属于该语义域，二者语义相容。但当前 Compiler 对 semantic-domain 模式实行“只要工具参数中同时出现任何字段就拒绝”的规则，因此第一轮 `value_distribution` 和第二轮修复调用 `rows_by_entity` 均以 `compiler_semantic_field_conflict` 被拒绝。

这说明严格契约解决了跨任务错绑风险，但 Planner 与 Compiler 的等价表达契约尚未闭合。后续应在编译层规范化相容冗余：若显式字段是语义域解析结果的子集，可去重并保留 provenance；只有字段超出语义域或二者确实矛盾时才拒绝。

#### 残留问题 B：有效计数证据没有跨轮保留给 Judge

第一轮 `count_records` 已返回总数 178，但 LLM Judge 因 Task 同时要求 `record_presence` 与 `count_or_distribution`，将该证据判为不足。第二轮补充的 `rows_by_entity` 又证明存在 178 条匹配记录，但第二轮 Judge 上下文主要包含本轮证据；第一轮未被接受的有效计数证据没有作为候选证据保留。第二轮因而只看到：

- 一个被判为重复调用的 `count_records`；
- 一个证明存在记录、并带 `total_count = 178` 的 `rows_by_entity`。

最终 Judge 仍未接受任何证据，工作流进入 correction，正确数字 178 没有进入用户可见答案。

后续应把“当前问题下所有已成功执行且 provenance 匹配的 answer evidence”作为跨轮候选集合，而不是只保留上一轮已被 Judge 接受的证据。同时，纯计数问题不应额外要求独立的 `record_presence`，或应明确规定 `total > 0` 已满足 presence。

## 5. 验收判断

| 检查项 | 结果 |
|---|---|
| Compiler provenance 传至 Executor/Judge/Composer | 通过 |
| 字段 mention 按 Task 子句绑定 | 通过 |
| 双筛选通道去重与冲突检测 | 通过 |
| 空页与零匹配区分 | 通过 |
| LLM Judge 默认启用 | 通过 |
| 单次真实 LLM 用例端到端返回完整答案 | 未通过 |

综合判断：计划内五项基础修复已落地并通过确定性回归，但唯一一次真实 LLM 核验暴露出两个新的集成缺口。当前版本不应据此宣称 V16 端到端修复完成；更准确的结论是“底层契约修复完成，真实多任务链路仍存在 Compiler 相容性过严和跨轮证据保留不足”。

## 6. 建议的下一修复批次

1. 将 semantic-domain 与显式字段的相容性判断由“共存即冲突”改为“解析后集合关系校验”。
2. Judge 每轮接收当前问题下全部有效、provenance 匹配的 answer evidence，并标记证据轮次，而不是丢弃前轮未接受但仍有效的证据。
3. 收紧 Planner 的 `required_semantics`：计数问题默认只要求计数证据；`total > 0` 可同时满足 record presence。
4. 为上述两项各增加确定性回归后，再由用户决定是否授权新的 LLM 核验；本次没有自动追加测试。

