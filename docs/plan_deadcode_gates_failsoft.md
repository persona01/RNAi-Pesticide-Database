# 废代码 / 死闸门 / “查到了就要说出来” 实施计划

状态：待执行　｜　范围锁定　｜　不包含性能优化

## 0. 范围

**做（三件）**
- A. 删除已确认零调用者的代码，并先把其中的知识搬到配置里。
- B. 清理死闸门：删掉不生效的参数与枚举；把重复检查合并；把会毁掉正确证据的检查降级。
- C. “查到了就要说出来”：证据已经拿到，就不能因为语义裁决或措辞问题整题失败。

**不做（本轮明确排除）**
- 性能优化（并行查询、单连接、调用次数、max_tokens）。
- 名字层重构（别名表、匹配类型、未命中三态）。
- 路由与字段绑定修复；测试题集重建；工具架构调整。
- 模型参数（thinking / 温度）；数据库结构与数据模型变更。

**唯一允许的例外**：C 里“空结果如何表述”只做最小改动（见 C2 的说明），不展开成三态。

---

## 1. 前置任务 T0：一行日志（必须先做）

**为什么**：B 和 C 都会减少拒绝、增加回答。没有日志，就无法证明“减少的是错误拒绝，而不是正确拒绝”。

**做什么**
- 在 `backend/services/ai_service.py` 的成功出口与失败出口各写一行结构化日志。
- 数据来源已存在：`WorkflowResult.timings`、`WorkflowResult.rounds`（`RoundTrace`）、`judge`、`stop_reason`。不要新增计时逻辑。

**字段（15 个，够用即可）**
`request_id, terminal, stop_reason, rounds, judge_accepted, evidence_total, gate_rejected, structural_fallback, composer_dropped, language_fallback, elapsed_ms, question_lang, error_code`

**验收**：任意一次真实请求，成功或失败都能看到一行；`stop_reason` 与 `judge_accepted` 有值。
**风险**：无（只写日志）。
**测试组**：`ai_assistant_core`。

---

## 2. 工作流 A：废代码清理

原则：**先搬迁、再删除；每批一个提交；删完比对行为不变。**

| ID | 对象 | 位置 | 动作 | 测试组 |
|---|---|---|---|---|
| A1 | `stable_hash_vector` + 仅它使用的 `hashlib` 导入 | `backend/services/ai_indexes/_common.py:61-86` | 删除 | `maintenance` |
| A2 | `get_shared_schema_index`、`get_shared_value_index` | `backend/services/ai_indexes/shared.py:12-24` | 删除；清理随之无用的 import | `maintenance` |
| A3 | `SchemaIndex` 整个模块 | `backend/services/ai_indexes/schema_index.py`（338 行） | **先**把 `_alias_variants` 里的字段同义词抽到 `backend/config/legacy_field_aliases.json`，再删模块，并更新 `ai_indexes/__init__.py` | `maintenance` |
| A4 | `Planner._retry_messages` | `backend/services/ai_assistant/planner.py:122-137` | 删除（修复重试属另立需求，本计划不实现，避免半成品） | `ai_assistant_core` |
| A5 | `load_help_reference`、`HELP_DOC_PATH`、`_help_reference_cache` | `backend/services/assistant_help.py:15,52,67-78` | 删除；保留 `PRODUCT_HELP_TERMS`（它仍在路由里） | `ai_assistant_core` |
| A6 | `EvidenceCatalog.schema_hints` | `backend/services/ai_assistant/catalog.py:459-474` | 删除 | `ai_assistant_core` |
| A7 | `EntityIndex.extract_hints` 及其专用常量 | `backend/services/ai_indexes/entity_index.py:321+` | **先**把目名别名表 `_ORDER_ALIASES` 抽到 `backend/config/pest_order_aliases.json`，再删方法 | `maintenance`、`entity_index` |
| A8 | `plan_only` 参数与分支 | `backend/api/ai_routes.py:203,245-246`；`backend/services/ai_service.py:122-134`、`_run_workbench_pipeline` 签名 | 删除。前端从不发送；删除后旧客户端若仍发送该字段，按普通请求处理，不报错 | `ai_assistant_core`、`workbench_stream` |
| A9 | `backend/benchmark_stage_latency.py` | 仓库根 | 移到 `tools/oneoff/` 并加“不维护、含生产 UUID”声明；不删除（唯一的历史耗时脚本） | 无 |
| A10 | 文档与实现不符 | `docs/ai_assistant_current_architecture.md`、`docs/ai_assistant_hybrid_rag_architecture.md` | 前者按代码重写；后者标注 `design/proposed`，并注明 `FTS5` 是 SQLite 语法、本项目为 PostgreSQL | 无 |

**执行步骤（每批都走一遍）**
1. 全仓搜引用：`backend / tests / scripts / tools / src / docs`，不只看 `backend/`。
2. 删前记录一次真实请求的输入输出（作为“行为不变”的对照）。
3. 删除 → 跑上表测试组 → `grep` 确认零引用。
4. 一个提交只做一批；提交信息写“删除 X，原因：零调用者”。

**验收**：测试组通过；`grep` 零引用；对照请求输出一致；`backend/app.py` 可正常导入。
**风险**：A3/A7 会带走唯一的别名知识 → 用同提交的 JSON 快照兜住。

---

## 3. 工作流 B：死闸门

| ID | 现状 | 改动 | 为什么安全 | 验证 |
|---|---|---|---|---|
| B1 | `seen_fingerprints` 一路传进 gate，`duplicate_tool_call` 也定义了，但 gate 里**从不检查** | 删除参数、枚举值与 workflow 里的 `seen` 变量；在删除处留一行注释说明“真正的去重属性能项” | 纯死代码；删掉后行为不变 | `smoke`、`ai_assistant_core` |
| B2 | 工具参数里的筛选条件必须与需求里的**完全相等**，否则拒绝（`compiler_scope_requirement_conflict`） | 放宽为：**只允许“参数是需求的子集”**；参数里出现需求没有的筛选仍然拒绝 | 子集时编译器会把需求筛选合并进来，最终 SQL 与需求一致；多出来的筛选才会导致少算，必须继续拦 | `ai_assistant_core` |
| B3 | `_validate_judge` 里“judge 接受绑定证据”硬失败 | 删除该分支 | 前面的 `_enforce_answer_evidence_roles` 已把所有非 answer 证据过滤掉，该分支不可达 | `ai_assistant_core` |
| B4 | judge 引用未知证据 ID 时整题失败（含 rejected 列表里的笔误） | 收窄：只对 **accepted** 里的未知 ID 失败；rejected 里的未知 ID 直接丢弃 | judge 的笔误不该毁掉整次回答 | `ai_assistant_core` |
| B5 | 回答类型与工具能力的预检（`_validate_operation`）直接拒绝 | 降级为诊断字段，不再拒绝 | 下游的覆盖度判定本来就会给出结论；预检只是重复一次，且它的映射表没写进提示词 | `ai_assistant_core` |

**共同验收**：同一批请求里，“因契约/相等/预检被拒”的数量下降，且回答质量不下降（用 20 题对照，见 §6）。
**回滚**：B 全部是小改动，按提交粒度回退即可。

---

## 4. 工作流 C：“查到了就要说出来”

### C1（核心）结构兜底

**问题**：judge 不接受证据时，流程走 `insufficient`，用户看不到已经查到的数据。

**改动**
1. 在每轮结束后，用已有的 `evaluate_requirements_for_tasks` 计算“结构完整证据”集合：该证据的字段与筛选范围满足某条回答需求。
2. 最终采用的证据 = `judge 接受 ∪ 结构完整证据`（仅限 answer 角色、`content_evidence`/`empty_evidence`）。
3. 使用结构兜底时，在 `limitations` 里追加一条固定说明，并标记 `structural_fallback=true`（供日志统计）。

**C1b 关键实现细节（不做这一步，C1 会静默失效）**
`answer_packet` 只接受 `disposition=accepted` 的证据（`evidence_uses_from_judge` 决定）。因此必须给 `evidence_uses_from_judge` 增加一个 `structural_ids` 参数，把兜底证据标记为 `accepted`，否则它们会在生成回答包时被过滤掉。

**风险**：可能把“形状对但语义偏”的证据当成答案。
**缓解**：只在 judge 一条都没接受时启用；必须字段+筛选都匹配；标记低置信；`limitations` 明示“未经语义复核”。

### C2 空证据分支改写

`workflow.py:629-644` 目前返回一句固定英文，丢掉了所有已执行查询。

**改动**：无可用证据时，输出“已尝试的查询清单”（工具 + 表组 + 筛选摘要）+ 明确说未取得可回答证据；`terminal` 仍为 `insufficient`。
**边界**：这里**不**引入“未解析/确实没有”的三态（属下一轮），只改表述与不丢信息。

### C3 答案校验：删句，不删题

`claim_validator` 的硬违规目前会让整个 Composer 阶段失败（用户看到 error）。

**改动**
1. 违规的 claim 直接丢弃，保留其余部分。
2. 追加一条 `limitations`：“部分表述因证据不足已移除”。
3. 如果丢弃后正文为空，用证据包做一份最小事实摘要（只含数字与记录数，不推断）。
**风险**：回答变得生硬。**取舍**：正确性优先，且这比“整题失败”好。

### C4 语言检查：先重试，再降级

`require_english` 发现任何中文就抛错 → 整题失败。

**改动**
1. 默认宽松：检测到非英文时，保留原文 + 标记 `language_fallback`，不再失败。
2. 提供环境变量 `ASSISTANT_LANGUAGE_STRICT=true` 恢复严格模式（给评测用）。
3. 是否增加“自动重写一次”留作后续（会增加一次模型调用，属性能项）。

---

## 5. 顺序与排期

| 天 | 任务 |
|---|---|
| 1–2 | T0 日志 |
| 3–5 | A1、A2、A4、A5、A6、A8（纯删除） |
| 6–7 | A3、A7（含别名快照）、A9、A10 |
| 8–10 | B1–B5 |
| 11–15 | C1、C1b、C2 |
| 16–18 | C3、C4 |
| 19–20 | 20 题对照、冻结、写 ADR |

依赖关系：C1 依赖 B5（否则预检仍会先把证据挡在门外）；C3 依赖 C1（否则没有“兜底证据”可显示）。

---

## 6. 验收（性质式，不按旧题逐条）

不使用旧题集的“逐题通过率”。改为五条性质，任一条不满足即不通过：

- **P1**：数据库返回了非空、且字段与筛选都匹配某条需求的证据时，最终回答里必须出现它的数字或记录；否则必须显式说明为什么没采用。
- **P2**：任何请求不得因语义类检查返回 error；只允许 `answer` 或 `insufficient`。
- **P3**：采用的证据数 > 0 ⇒ 用户可见回答非空。
- **P4**：中文提问不得因语言检查整题失败。
- **P5**：每次请求有一行日志，且能回答“哪个闸门拦了它”。

**测量方法**：`20 题对照表`（问题 / 改动前结果 / 改动后结果 / P1–P4 是否满足）+ T0 日志。改动前后各跑一次，逐题比对。
**测试组**：`ai_assistant_core` + `ai_assistant_report_compat`（跨模块，按 AGENTS.md 合并运行）。

---

## 7. 回滚

- 每个工作流一个开关：`ASSISTANT_GATES_SOFT`（B）、`ASSISTANT_DELIVERY_SOFT`（C1/C2）、`ASSISTANT_CLAIM_SOFT`（C3）、`ASSISTANT_LANGUAGE_STRICT`（C4）。
- 开关关闭 = 当前行为，便于 A/B 与现场回退。
- A 不需要开关（零调用者，按提交回退）。

---

## 8. 风险与待决

| 风险 | 影响 | 缓解 |
|---|---|---|
| 结构兜底把“形状对、语义偏”的证据当答案 | 答错 | 仅在 judge 零接受时启用；字段+筛选双匹配；低置信 + limitations |
| B2 放宽后 planner 注入额外筛选 | 少算 | 只允许“子集”，多出来的仍然拒绝 |
| C3 删句后回答生硬 | 体验 | 保留数字摘要；后续再优化措辞 |
| A3/A7 删除带走别名知识 | 未来工作返工 | 同提交的 JSON 快照 |
| 没有 20 题对照表 | 无法验收 | **待你确定出题人与时间**（唯一阻塞项） |

**需要你拍板**
1. 语言检查默认宽松（推荐）还是严格？
2. `insufficient` 是否保留为终态？（建议保留，但必须附“试过什么”）
3. 20 题由谁出、什么时候能给？（P1–P4 的验收依赖它）

---

## 9. 实施记录（本轮已完成）

已确定的三个决定：语言检查默认宽松；`insufficient` 保留为终态；不做 20 题验收，直接完成修改。

**T0 日志（完成）**
- `backend/services/ai_service.py`：新增 `_log_delivery` / `_log_failure`，成功与三条失败路径各记一行 `assistant_delivery`。

**A 废代码（完成 7/9）**
- A1 `_common.py`：删除 `stable_hash_vector`、`cosine_similarity`、`load_json`、`jaccard_score` 及随之无用的 `hashlib/json/math/Path` 导入。
- A2 `shared.py`：删除 `get_shared_schema_index`、`get_shared_value_index` 及 `SchemaIndex/ValueIndex` 导入。
- A3 `schema_index.py`：字段别名表迁移到 `backend/config/legacy_field_aliases.json`；模块改为 tombstone；`ai_indexes/__init__.py` 不再导出。
- A4 `planner.py`：删除 `_retry_messages`。
- A5 `assistant_help.py`：删除 `load_help_reference`、`HELP_DOC_PATH`、`_help_reference_cache` 及 `pathlib` 导入。
- A6 `catalog.py`：删除 `schema_hints`。
- A7 `entity_index.py`：目名别名表迁移到 `backend/config/pest_order_aliases.json`；删除 `extract_hints`、`_is_valid_literal_species`、`_LITERAL_SPECIES_RE` 与两个停用词集合；移除 `import re`。
- A10 文档：重写 `ai_assistant_current_architecture.md`；`ai_assistant_hybrid_rag_architecture.md` 顶部标注为设计稿。

**A 未执行（需 shell 或另议）**
- A8 `plan_only`：未删除。原因：SSE 测试有 5 处假函数按旧签名传入该参数，且接口现以 400 拒绝；删除需同步改测试与其断言的 API 行为，风险高于收益。建议单独一轮处理。
- A9 `benchmark_stage_latency.py`：本环境无法执行 shell，未移动。请执行：
  `mkdir tools/oneoff` + `Move-Item backend/benchmark_stage_latency.py tools/oneoff/`
- 物理删除 `backend/services/ai_indexes/schema_index.py`：`Remove-Item backend/services/ai_indexes/schema_index.py`

**B 死闸门（完成）**
- B1 删除 `seen_fingerprints` 参数、`duplicate_tool_call` 枚举值与 workflow 中的 `seen` 集合（同轮去重属性能项，未实现）。
- B2 筛选条件只允许“参数是需求的子集”；多余条件仍拒绝（避免少算）。
- B3 删除不可达的 `V16_JUDGE_ACCEPTED_BINDING` 分支。
- B4 unknown / cross-task 校验收窄到 accepted id；rejected 里的笔误 ID 不再整题失败。
- B5 `_validate_operation` 改为 `_operation_mismatch`，降级为 `diagnostics` 记录。

**C 查到了就要说出来（完成）**
- C1 结构兜底：`workflow._structural_fallback_ids`，仅对“Judge 零接受的 task”启用。
- C1b `evidence_uses_from_judge(..., structural_ids=...)` 标记 `structural_fallback`，否则证据包会静默过滤。
- C2 空证据分支：输出“已尝试的查询清单”，`terminal` 仍为 `insufficient`。
- C3 答案校验：`_deliver_without_unsupported_claims` 删句、丢无效引用、必要时回退到证据包事实摘要。
- C4 语言检查：默认宽松（保留原文 + `LANGUAGE_FALLBACK_LIMITATION`），`ASSISTANT_LANGUAGE_STRICT=true` 恢复严格。

**新增开关**：`ASSISTANT_GATES_SOFT` / `ASSISTANT_DELIVERY_SOFT` / `ASSISTANT_CLAIM_SOFT`（默认 true）、`ASSISTANT_LANGUAGE_STRICT`（默认 false）。

**未运行测试**：本工作区无法执行 shell（沙箱 ACL 报错），因此以下命令需你本地执行：
```
python scripts/testing/test_router.py --group-id ai_assistant_core
python scripts/testing/test_router.py --group-id ai_assistant_report_compat
python scripts/testing/test_router.py --group-id maintenance
python scripts/testing/test_router.py --group-id smoke
```
两个测试已随之更新：`test_ai_assistant_runtime_gate.py`（去掉 `seen_fingerprints`）、`test_ai_assistant_single_judge_authority.py`（未知 rejected id 不再整题失败）。

---

## 10. 第二批：进一步放松闸门（按选择执行）

> 执行期间工作区发生重命名：`services/v16` → `services/ai_assistant`，`EvidenceWorkflowV16` → `AssistantWorkflow`，配置常量 `V16_*` 软开关 → `ASSISTANT_*`（环境变量名未变）。本批改动已按新命名落地。

**已改（第一部分 2、3、4、6）**

| # | 位置 | 改动 |
|---|---|---|
| 2 | `workflow._merge_tasks` | 删除任务身份冲突硬失败。措辞与依赖以首轮为准，需求契约仍采纳最新一轮——这正是 `test_ai_assistant_p0_contract_regressions.py::test_semantic_replan_replaces_requirements_but_preserves_task_identity` 期望的行为 |
| 3 | `planner._validate` | 允许任务没有 `answer_requirements`（澄清/准备类任务），不再整题失败 |
| 4 | `workflow._validate_judge` | judge 引用未知 task 时丢弃该条 judgement 并返回净化后的对象；调用点改为 `judge = self._validate_judge(...)` |
| 6 | `contracts.CompareCountParams` + `compiler.compare_scopes` + `_params_from_intent` | 对比不再要求“恰好两组”：`scopes` 改为 `tuple[tuple[ScopeFilter,...], ...]`（≥1 组）；扁平 dict 列表按“每项一组”归一；按需求组数逐组编译 |

**已改（第二部分 7、8、9、10、12）**

| # | 位置 | 改动 |
|---|---|---|
| 7 | `workflow._structural_fallback_ids` | 从“全部需求满足”改为“**至少一条**需求完整即纳入兜底”，未满足项由 limitations 标注 |
| 8 | 同上 | 去掉“judge 零接受才启用”的限制，同一 task 内与 judge 结果取并集 |
| 9 | `workflow` 停止条件 | 新增 `deliverable_partial`：已可交付、无待执行意图、且已用掉一次重规划时停止；`hard_gate_reject` 优先级提到最前 |
| 10 | `workflow._completed_tasks` | 新增 `tasks` 参数；至少一条需求完整的任务也算完成，依赖链不再等 judge 批准 |
| 12 | `planner._validate_reference_shapes` + `compiler._value_ref` | 允许 `value_from.source` 短写；编译期只在能解析到已计划意图或已有证据时才接受，否则仍报错 |

**未改（保留原状）**
- 第一部分 #1：Judge 输出不合 schema 仍会导致整题失败——它需要与“judge 不可用”的兜底路径一起设计，单独放松风险更大。
- 第一部分 #5：源集合“双权威”（`compiler_source_not_in_requirement` / `compiler_ambiguous_source_set`）仍拒绝——会牵动覆盖度判定，留待下一轮。

**测试影响**
- 未删除任何断言这三个错误码的测试（`V16_PLANNER_TASK_IDENTITY_CONFLICT`、`V16_JUDGE_UNKNOWN_TASK`、`planner_missing_task_requirements` 在测试中均无引用）。
- 对比参数的既有构造（两组的 `CompareCountParams`）在新类型下仍然合法。
- 本轮同样未运行测试（shell 不可用），请执行：
```
python scripts/testing/test_router.py --group-id ai_assistant_core
python scripts/testing/test_router.py --group-id ai_assistant_report_compat
python scripts/testing/test_router.py --group-id maintenance
python scripts/testing/test_router.py --group-id smoke
```


