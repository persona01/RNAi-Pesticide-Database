# EvidenceWorkflowV16 方案B修复与核验报告

日期：2026-07-28

## 1. 结论

方案B已完成实现与回归核验。此次整改覆盖 Judge 证据角色隔离、任务合同与检查点隔离、证据投影一致性、Composer 引用约束，以及 canonical gene 在数据库统计前的统一映射。

自动化回归全部通过：

- V16 主回归：144/144
- 全测试发现集：353/353
- 本次新增的投影、Composer 与 canonical gene 专项测试：17/17

按约定只执行了一次真实 LLM 用例，未重试：

- 用例：V16-E-017
- 原始问题：For a canonical gene Pxwhite, show RNAi effect context and numbers.
- 结果：通过，terminal 为 `answer`
- 数据库答案：Pxwhite 对应 2 条 RNAi effect records
- Judge：`enough=true`
- 数值答案证据：`count_records` 产生的独立 answer evidence
- 原故障 `judge accepted binding evidence as answer evidence`：未复现
- 总工作流耗时：30.31 s
- 单用例外层总耗时：48.73 s

真实运行原始结果保存在：

`docs/query_test/v16_scheme_b_full_fix_single_llm/v16-smoke-20260728T131419Z.json`

## 2. 已完成的修复

### 2.1 Judge 证据角色和任务归属

- Judge 上下文只公开各任务允许接受的 answer evidence ID。
- grounding requirement 不再向 Judge 暴露 binding evidence ID。
- Judge 输出在进入严格校验前执行引用净化：
  - 删除未知证据 ID；
  - 删除跨任务证据 ID；
  - 删除 binding evidence ID；
  - 删除无效或被拒绝证据 ID。
- 严格校验增加跨任务和非 answer evidence 的防御性检查。
- 每条证据记录完整覆盖和部分覆盖的 requirement ID，避免只靠全局状态推断。

### 2.2 任务修订和检查点隔离

- Task 增加内部 `revision`。
- 仅措辞变化不会创建新任务合同。
- requirements 或 depends_on 发生结构变化时必须提升 revision。
- 检查点同时绑定问题指纹和任务需求合同指纹。
- 不同问题或不同任务修订不再恢复旧 answer evidence。
- 同一问题、同一任务合同的重试仍可复用已有有效证据。

### 2.3 Planner、Judge 与 Composer 的信息一致性

- 证据投影不再按字典前若干字段机械截断。
- `search_fields`、作用域、分页、effect direction 等关键查询语义被保留。
- Planner preview 支持记录、效应和跨表比较结果。
- EvidenceBundle 不再绕过投影直接向 Composer 传递原始 facts。
- Composer 使用与 Judge 一致的已接受证据集合和 requirement coverage。
- Composer 的修复轮保留完整原上下文，不再因修复提示覆盖问题、任务或证据。

### 2.4 Composer 硬约束

- 引用未接受、binding、跨任务或 rejected evidence 均为硬违规。
- 数据库型数值回答存在数值但没有可核验 claim 时为硬违规。
- 数值 claim 与证据不一致时为硬违规。
- 纯概念回答仍允许不使用数据库 claim。

### 2.5 canonical gene 映射

- 数据库原始 `Target Gene` 值在筛选和统计前使用同一 GeneIndex 进行保守映射。
- 只合并唯一、精确且无歧义的 canonical/alias 值。
- `Snf7` 与 `SNF7` 统一后合计为 72，超过 `EcR` 的 52。
- 歧义值或未映射值保持原值，不采用模糊首候选。
- count、rows、effect、comparison 和 count-by-field 共用同一规范化筛选逻辑。

## 3. V16-E-017 证据链核验

此次真实运行将混合问题拆分为概念回答和数据库计数。数据库部分的证据链为：

1. `gene_value_search` 将 Pxwhite 绑定到 canonical gene。
2. `count_records` 使用该绑定执行数据库计数，返回总数 2。
3. Judge 接受计数证据并判定任务证据充分。
4. Composer 输出 “The total number of RNAi effect records for the canonical gene Pxwhite is 2.”

因此，本题的数值结论不是由 binding evidence 单独支持，也没有再次触发原来的证据角色越权中止。

## 4. 保留观察项

真实 trace 中，`gene_value_search` 因 Planner 标记为 `binding_and_answer`，仍生成了一个后缀为 `:answer` 的角色副本。它被用于说明 Pxwhite 是数据库中的 canonical value，但没有用于支持“2条记录”这一数值结论；数值结论由 `count_records` 证据单独支持。

这不构成本次原故障的复现，但说明 `binding_and_answer` 仍是一个可进一步收紧的边界：后续可要求 value-search 只有在用户明确询问“该值是否存在、如何规范化或有哪些候选值”时才能生成 answer 副本。由于本轮约定只执行一次 LLM 用例并立即报告，此观察项未触发第二次修改—LLM循环。

## 5. 验收判断

- Judge 不再直接接受 binding evidence 作为数据库数值答案证据：通过。
- 跨任务、未知和被拒绝证据不能进入最终引用：通过自动化测试。
- 检查点不会跨问题或跨任务合同污染：通过自动化测试。
- Judge 与 Composer 不再通过原始 EvidenceBundle 形成事实旁路：通过自动化测试。
- canonical gene 映射在统计和筛选前统一执行：通过自动化测试。
- V16-C-004 的 Snf7/SNF7 统计根因：已修复并通过确定性测试。
- V16-E-017 原证据角色错误：一次真实 LLM 核验未复现。

## 6. 范围说明

本次没有修改公共 API 或数据库 schema，没有重新运行整套 LLM 题库，也没有进行第二次真实 LLM 用例。工作区原有的其他未提交修改保持不变。
