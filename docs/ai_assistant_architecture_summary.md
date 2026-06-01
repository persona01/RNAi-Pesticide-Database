# 当前数据库 AI Assistant 架构整理

生成日期：2026-05-30 &emsp; 代码基线：`D:\Profession\RNAi_Database\project\quasar-main`

说明：本文档按「实现目标 -> 架构层技术思路 -> 批次压力测试结果 -> 当前结论」的顺序整理，数据均取自当前工作区的代码实现与探针运行结果。

---

## 1. 实现目标

当前 AI Assistant 的目标不是让大模型直接操作数据库，而是把自然语言问题稳定地转换为受控、可校验、可执行的数据库查询或产品说明回答。整体目标拆为四类：

| 目标 | 说明 |
|------|------|
| 自然语言访问 RNAi 数据库 | 用户可以用英文或中文询问 SIGS、HIGS、MIGS、VIGS、Others 数据表中的记录、统计、比较和证据问题。系统自动将自然语言转为结构化 SQL 计划并执行。 |
| 降低 LLM 幻觉风险 | LLM 主要用于回答组织和兜底规划；数据库查询路径由路由、索引、槽位绑定、骨架计划、校验器和 SQL Builder 共同控制。LLM 不直接生成 SQL，也不被信任为数据库事实来源。 |
| 支持复杂查询形态 | 当前链路覆盖 record lookup（记录查询）、aggregate query（聚合统计）、evidence lookup（证据检索）、compare（对比分析）、distribution（分布）、rank（排名）、list/lookup 等多种查询形态。同时支持 product_help（产品帮助）、concept_answer（概念问答）、frontend_navigation（导航跳转）。 |
| 前端可直接消费结果 | 后端返回 Markdown、SQL 结果表、metadata、searchable_focus 和多任务标记；前端 Vue/Quasar 渲染标题、段落、列表、代码块、数据表和追问建议。 |

---

## 2. 总体架构图

总体数据流：用户输入进入 Vue/Quasar 前端，经 `/ai/chat` 进入 Flask API；API 层做限流、超时和线程池隔离；`get_ai_response` 作为编排中心，按能力路由进入产品帮助、概念回答、页面跳转、单任务数据库查询或多任务查询；数据库查询路径再经过检索、槽位绑定、计划骨架、校验、SQL 生成、PostgreSQL 执行和答案合成。

```
用户输入 (Vue/Quasar)
  → /ai/chat (Flask API)
    → RequestLimiter (窗口限流 + 日限额)
      → ThreadPoolExecutor (max_workers=4, timeout=AI_CHAT_TIMEOUT_SECONDS)
        → get_ai_response (编排中心)
          ├─ product_help → RAG 文档检索 → AnswerSummarizer
          ├─ concept_answer → LLM 概念解释
          ├─ frontend_navigation → UI 跳转指令
          ├─ database_query (单任务)
          │    → HybridRetriever → TrustedSlotBinder → PlanSkeletonBuilder
          │    → PlanValidator → SqlBuilder → ToolExecutor → ResultNormalizer
          │    → ResponseSynthesizer
          └─ database_query (多任务)
               → MultiTaskDecomposer → SubTaskScheduler
               → normalize_multi → synthesize_multi
```

架构图参考：`AI_assistant_architecture_assets/ai_assistant_architecture.svg`（总体架构）与 `ai_assistant_layers.svg`（分层技术图）。

---

## 3. 分层技术思路

### 3.1 前端交互层

对应文件：`src/pages/Tools/AssistantPage.vue`、`src/components/AIassistant/ChatWidget.vue`、`src/components/AIassistant/MarkdownAnswer.vue`。

技术思路：前端提供两个入口——完整 Assistant 页面和全站悬浮 ChatWidget。两者都把会话消息整理为 OpenAI-style messages 后调用 `sendAiChatMessage`。响应侧兼容 Markdown、SQL 代码块、SQL 结果表、JSON 路由意图、错误重试和 `searchable_focus`。当后端返回表范围时，前端可以把 AI 上下文写入 sessionStorage，供后续筛选联动。

关键点：
- MarkdownAnswer 组件负责渲染标题、段落、列表、代码块、表格和 LaTeX
- 支持 followup_questions 追问建议的展示和点击
- error 状态与 retry 机制：网络超时、500 错误、空响应均有降级提示

### 3.2 API 保护层

对应文件：`backend/api/ai_routes.py`、`backend/services/request_limiter.py`。

技术思路：`POST /ai/chat` 是主入口。它先按客户端 IP 做窗口限流和日限额控制，然后用 `ThreadPoolExecutor(max_workers=4)` 执行 `get_ai_response`，并用 `AI_CHAT_TIMEOUT_SECONDS` 做整体超时保护。SQL 模式关闭时，接口会剥离 SQL 查询、SQL 结果和数据字段，避免前端继续展示数据库执行细节。`/sql/execute` 为受控 SQL 直接执行接口，仅管理员可用。

关键点：
- `RequestLimiter`：IP 级别 1 分钟窗口 + 每日总次数上限
- `AI_CHAT_TIMEOUT_SECONDS`（默认 60s）：防止无限等待
- 错误分级返回：intent_mismatch / missing_scope / schema_drift / execution_failure

### 3.3 能力路由层

对应文件：`backend/services/capability_router.py`、`backend/services/semantic_frame_policy.py`。

技术思路：路由层先把问题归到顶层能力：`product_help`、`concept_answer`、`frontend_navigation`、`database_query` 或 `ambiguous_capability`。它依赖规则、关键词、表名显式提及、查询表面归一化（`normalize_query_surface`）和数据动作词，而不是让查询模式向量直接决定 SQL/非 SQL 边界。进入数据库查询后，路由层再细分为 `record_lookup`、`aggregate_query`、`evidence_lookup`、`compare_query` 等子能力。

**SemanticFramePolicy (v10)**：基于证据的能力策略评估。提取语义帧信号（structured_signals、language_profile、record_grounding、concept_grounding、output_specificity 等），综合评估路由置信度和警告。v10 覆盖 200 条探针用例，10 个语义组。

硬约束：
- `product_help` 永远不能生成 tables、SQL 或「无数据」回答
- `data_*` 必须在 SQL 前得到合法非空表范围和已验证列集合
- `clarify` 仅在两个候选实体都存在数据且选择不同实体会明显改变答案时触发

### 3.4 混合检索层

对应文件：`backend/services/hybrid_retriever.py`、`backend/services/ai_indexes/*`。

技术思路：检索层不是直接给答案，而是给后续规划提供上下文和候选证据。它同时检索以下五类索引：

| 索引类型 | 用途 | 检索方式 |
|----------|------|----------|
| **Schema 索引** | 表/列/别名/字段含义/允许取值 | 字段名精确匹配 + 别名匹配 + 向量检索字段描述 |
| **Entity 索引** | 物种/害虫实体归一化映射 | 精确别名 → 归一化字典 → 模糊匹配 → 分类查找 → 向量候选 → LLM 兜底 |
| **Value 索引** | 字段取值归一化（如 High/Medium/Low） | 字典查找优先 → 枚举校验次之 → 向量仅作弱候选 |
| **Query Pattern 索引** | 查询模板向量召回（BGE-small-zh-v1.5, 195 条嵌入） | 向量搜索为主 → 元数据意图过滤 → 可选重排序 |
| **Relationship 索引** | 表关系/RNAi 方法映射规则 | 规则精确匹配 |

核心原则：**检索负责补上下文，不负责替代事实查询。** 向量检索不能被视为实体等同 — 它只能召回候选，最终实体必须对照数据库取值目录验证。

### 3.5 槽位绑定层

对应文件：`backend/services/trusted_slot_binder.py`。

技术思路：这是模糊检索到 SQL 过滤条件之间的安全边界。`TrustedSlotBinder` 只把可信实体来源、schema 字段模式、上下文模式和规范值映射转换成 `BoundSlot`。每个槽位带 `column`、`value`、`operator`、`source`、`confidence`、`slot_type` 和 `table_scope`。后续 SQL filter 只能来自这些可信槽位，从而降低把普通文本误绑定为 SQL 条件的风险。

关键点：
- 只接受来自 entity_index、value_index、schema_index 的绑定源
- 拒绝未经验证的字段名和自由文本值
- operator 白名单：`=`、`IN`、`LIKE`、`>`、`<`、`>=`、`<=`、`!=`
- slot_type 分类：`entity`、`enum`、`numeric`、`text`、`field`

### 3.6 计划骨架层

对应文件：`backend/services/plan_skeleton_builder.py`、`backend/services/query_shape_resolver.py`、`backend/services/scope_resolver.py`。

技术思路：系统先生成确定性的 `PlanSkeleton`，锁定 `operation`、`tables`、`select`、`aggregations`、`group_by`、`filters`、`output_mode` 等关键字段。对于常见 list、lookup、rank、distribution、compare、count 等形态，骨架可以直接生成可执行计划；只有骨架不足时才调用 LLM 生成补充 plan，并通过 merged plan 模式严格限制 LLM 能修改的字段。

**QueryShapeResolver**：根据问题表面特征（关键词、术语、操作词）解析操作类型。已内置「热门靶基因」、「研究最多的物种」等高频分析操作的语义模板，防止关键字段被 LLM 猜测补全。

**ScopeResolver**：独立于实体识别，根据 RNAi 方法约束确定表范围。如「spray-induced」→ sigs；「dsRNA 对 CHS1 的沉默效果」→ 五表全查。

### 3.7 澄清与稀有实体保护层

对应文件：`backend/services/clarification_gate.py`、`backend/services/rarity_gate.py`、`backend/services/pending_clarification_store.py`。

技术思路：当物种、目标或能力边界不明确时，系统不会强行查询，而是返回 `mode=clarify` 并保存 pending clarification。用户后续选择候选项后，系统用原始问题加选定实体继续执行。稀有实体保护（`rarity_gate`）用于避免低置信实体被当作确定对象查询，优先转入说明或澄清路径。

澄清触发条件（仅在高影响歧义时触发）：
- 两个候选实体都存在数据，且选择不同实体会明显改变答案
- 请求要求执行动作但缺失不可推导的范围
- 统计维度确实不明确且不同解释不能同时呈现

**ClarificationGate**：对每次请求评估是否需要澄清。检查维度包括：
- 操作类型为 `CLARIFY` 且没有已解析上下文 → 空请求澄清
- 语义 IR 中存在 `blocking_slots`（目标害虫歧义）→ 要求选择
- 通用目标查询（如「列出记录」）未附带已解析实体 → 要求指定物种
- 同义物种存在多个高置信候选（score >= 0.85，差值 < 0.05）→ 列出选项供选择
- 对比类问题（含 compare/contrast/difference/vs 关键词）→ 允许模糊，不澄清

**RarityGate**：低置信稀有实体安全门。当物种候选 score < 0.78 且非字面量匹配（source != literal_query）时，标记为低置信稀有实体，阻止强制走数据库路线。原因是低置信实体可能指向错误物种，强行 SQL 查询比返回澄清更危险。

**PendingClarificationStore**：基于会话的内存存储（TTL 900s）。每个 session 最多一个开放澄清。支持多任务子问题槽位级解析，记录 `SlotProvenance`（槽位、值、来源、分数）。用户选择候选项后，系统用原始问题 + `selected_value` 继续执行。

### 3.8 追问生成层

对应文件：`backend/services/answer_summarizer.py`（`generate_followup_questions` 方法）。

技术思路：每次回答生成后，系统基于已执行结果自动生成 2-3 条追问建议。追问生成使用 LLM，但输入不是凭空猜测——它基于当前回答的 `searchable_focus`（可检索焦点）、已解析实体、已查表范围和实际结果数据，确保追问在数据库可回答范围内。

关键点：
- 追问生成受 `searchable_focus` 约束：只建议能在当前表范围内通过后续 SQL 回答的问题
- 追问去重：基于 casefold 归一化去重，最多 3 条
- 追问输出为 `followup_questions` 数组，前端 `ChatWidget` 渲染为可点击的建议按钮
- 如果结果为空或查询失败，追问自动关闭（不展示）

### 3.9 问题校正与错误恢复层

对应文件：`backend/services/error_recovery_advisor.py`。

技术思路：当执行失败（execution_failed、intent_mismatch、missing_scope、schema_drift 等）时，系统不会简单返回错误信息，而是构建数据库上下文（schema 结构、已识别表、已识别值映射、已绑定槽位），通过 LLM 将原始问题改写为 2-3 条更精确、可回答的候选问题，以 `mode=query_correction` 返回给前端。

关键点：
- `ErrorRecoveryAdvisor.suggest_query_corrections()`：接收 `original_query`、`error_code`、`error_detail`、`database_context`，调用 LLM 生成校正候选
- `build_database_context()`：从 hints/plan 提取纯 schema 级上下文（表、列、枚举值、已绑定槽位），**不包含已执行 SQL 行数据**，防止上下文泄露
- `correction_response()`：构造结构化校正响应，包含 `correction_candidates`（label/value 对），前端渲染为可点击的候选问题按钮
- `busy_response()`：模型繁忙时返回 `mode=error` + `error_code=model_busy`，附带 `retry_query` 供前端重试
- 语言感知：根据问题中是否含中文自动选择中文/英文校正提示语
- 校正候选规范化：去重、截断至最多 3 条，确保候选简洁可用

### 3.10 计划校验与 SQL 生成层

对应文件：`backend/services/plan_validator.py`、`backend/services/sql_builder.py`。

技术思路：`PlanValidator` 负责把工具、表、列、过滤条件、聚合和排序做规范化，并拒绝非法表、非法列、非法操作符、分类效率字段上的数值聚合，以及未由可信槽位支持的 SQL filter。`SqlBuilder` 只根据通过校验的 plan 生成参数化 PostgreSQL 查询；多表查询使用 `UNION ALL`，聚合/分组场景会包一层 source 子查询。SQL 字符串不是由 LLM 直接输出的。

关键点：
- 启动时从真实数据库构建 `RuntimeSchemaSnapshot`，静态 schema 仅作开发提示
- 跨表聚合仅允许公共列；非公共列转为各表独立查询或显式 `NULL AS column`
- `schema_matches` 只能给 LLM/模板排序参考，不能未经许可自动加入 select
- 错误分级：`intent_mismatch` / `missing_scope` / `schema_drift` / `no_matches` / `execution_failure`
- 禁止把前三类错误表述为「没有数据」

### 3.11 执行与答案合成层

对应文件：`backend/services/tool_executor.py`、`backend/services/result_normalizer.py`、`backend/services/response_synthesizer.py`、`backend/services/answer_summarizer.py`。

技术思路：`ToolExecutor` 只执行白名单工具：`sql_query`、`open_table`、`answer`、`clarify`。SQL 执行后返回 `columns`、`rows`、`row_count` 和 `generated_sql`。`ResultNormalizer` 统一单任务或多任务结果形态，带 sample_rows（前 10 行）、truncated 标记和 searchable_focus。`ResponseSynthesizer` 生成 Markdown、表格 payload、metadata、searchable_focus 和前端的 followup_questions。`AnswerSummarizer` 使用 LLM 基于真实结果生成 Markdown 格式回答。

**回答合同（强制披露）**：
- 已解释范围：标准物种、方法/表范围、效果阈值或排序规则
- 完整性信息：匹配记录数、唯一靶基因数、显示条数、是否截断
- 歧义提示：采用的俗名映射及可切换的候选
- 无匹配与系统失败分离：无匹配只在 SQL 返回 0 行时使用

### 3.12 多任务编排层

对应文件：`backend/services/multi_task_decomposer.py`、`backend/services/subtask_scheduler.py`。

技术思路：`get_ai_response` 先判断是否为多任务问题。若是，`MultiTaskDecomposer` 拆分子问题，`SubTaskScheduler` 以共享 scope 执行每个子任务，再由 `ResultNormalizer.normalize_multi` 和 `ResponseSynthesizer.synthesize_multi` 合并结果。当前调度使用 serial 执行，重点是保证每个子任务的表范围、实体解析和执行上下文的正确传递。

---

## 4. 批次压力测试结果

### 4.1 批次总览

| 批次 | 生成时间 | 用例数 | 通过 | 失败 | 通过率 | 平均耗时 | 最小耗时 | 最大耗时 | 说明 |
|------|----------|--------|------|------|--------|----------|----------|----------|------|
| v5 after v7 normalization | 2026-05-28 20:11 | 150 | 150 | 0 | **100.0%** | 33.98ms | 22.35ms | 59.27ms | 旧复杂逻辑批次在新归一化后全通过 |
| v6 after v7 normalization | 2026-05-28 20:11 | 100 | 99 | 1 | **99.0%** | 32.73ms | 0.30ms | 60.93ms | 全链路探针稳定，仅 1 个合同差异 |
| v7 after normalization | 2026-05-28 20:11 | 50 | 45 | 5 | **90.0%** | 31.60ms | 17.68ms | 50.20ms | 归一化后通过率稳定在 90% |
| v7 after binder upgrade | 2026-05-28 21:11 | 50 | 45 | 5 | **90.0%** | 31.88ms | 17.37ms | 48.40ms | 槽位绑定升级后耗时基本不变 |
| v8 slot coverage | 2026-05-28 22:24 | 50 | 40 | 10 | **80.0%** | 33.02ms | 22.23ms | 91.43ms | 最新批次偏槽位边界和复合条件，失败集中在 probe contract |

### 4.2 v8 批次分组明细

v8 失败层分布：sub_capability 2 例，probe_contract 8 例。说明当前实现的主链路性能稳定，但 v8 新增的槽位合同更严格——复合多条件、字段 present/available、同一句中多个效率或证据字段绑定仍是主要改进点。

| 分组 | 用例数 | 通过 | 失败 | 平均耗时 |
|------|--------|------|------|----------|
| single_base | 20 | 17 | 3 | 34.33ms |
| single_evidence | 3 | 2 | 1 | 28.72ms |
| single_specific | 15 | 14 | 1 | 28.43ms |
| compound_multi | 12 | 7 | 5 | 37.66ms |

### 4.3 查询模式向量评估 (Query Pattern Vector Eval, n=50)

模型: BGE-small-zh-v1.5 (sentence-transformers 本地部署), 195 条预计算嵌入, 50 条缓存查询向量。

| 指标 | 值 |
|------|-----|
| Top-1 精确命中率 | **92.0%** (46/50) |
| Top-3 精确命中率 | **94.0%** (47/50) |
| Top-5 精确命中率 | **98.0%** (49/50) |
| 平均 Top-1 分数 | **0.9457** |
| 平均延迟 | 146.46 ms |
| 中位延迟 | 27.77 ms |
| P95 延迟 | 36.41 ms |

失败案例 (4/50)：
- `case_06`: 「Show HIGS records for Helicoverpa armigera.」预期 `species_records_by_method`，Top-1 命中 `count_by_species`（score 0.8999）
- `case_10`: 「Which target genes were tested in multiple pest species?」预期 `multi_species_genes`，Top-1 命中 `species_ranking_by_records`（score 0.8243）
- `case_37`: 「What phenotypes are most common after RNAi?」预期 `phenotype_distribution`，Top-1 命中 `phenotype_by_method`（score 0.9621，Top-3 含预期）
- `case_44`: 「Is feeding more effective than spraying?」预期 `feeding_method_comparison`，Top-1 命中 `efficiency_by_method`（score 0.7279，最低分）

### 4.4 速度探针 (Speed Probe, n=24)

生成时间: 2026-05-28 12:44:44 +0800。24 个用例，按 4 个复杂度 tier 分组，每用例 1 次运行，无 warmup。

**总体统计**：

| 指标 | 值 |
|------|-----|
| 最小值 | 1.87 ms |
| 中位数 | **21.05 ms** |
| 均值 | 150.19 ms |
| P95 | **39.25 ms** |
| 最大值 | 3107.00 ms |

**各阶段延迟 (ms)**：

| 阶段 | Mean | Median | P95 | Max |
|------|------|--------|-----|-----|
| 路由 (Route) | 4.74 | 4.74 | 6.10 | 7.19 |
| 检索 (Retrieval) | 12.42 | 11.46 | 18.30 | 20.50 |
| 数据库查询 (DB) | 129.20 | 0.64 | 3.51 | 3082.02 |
| LLM 调用 (LLM) | 1.65 | 0.00 | 6.61 | 22.32 |
| 合成 (Synthesis) | 0.00 | 0.00 | 0.00 | 0.00 |

> DB 阶段均值 129.20ms 主要被一个 3082.02ms 的离群 SQL 查询拉高。排除这个离群点后，绝大多数查询的 DB 阶段在 0-4ms 左右。LLM 阶段仅部分用例触发（product_help/概念问答路径）。

**按 Tier 延迟统计**：

| Tier | 用例数 | Min | Median | Mean | P95 | Max |
|------|--------|-----|--------|------|-----|-----|
| Tier 1 | 6 | 1.87ms | 21.75ms | 23.09ms | 38.91ms | 39.75ms |
| Tier 2 | 6 | 18.68ms | 23.12ms | 537.56ms | 2338.01ms | 3107.00ms |
| Tier 3 | 6 | 17.83ms | 21.05ms | 21.58ms | 26.39ms | 26.93ms |
| Tier 4 | 6 | 14.02ms | 17.82ms | 18.54ms | 23.98ms | 25.29ms |

> Tier 2 的均值/P95 被包含跨表全扫描的 1 个慢用例显著拉高。

### 4.5 语义帧策略探针 v10 (Semantic Frame Policy Probe, n=200)

200 条探针用例，10 个语义组，用于验证 CapabilityRouter + SemanticFramePolicy 的意图分发准确性。

**各 Group 分布与主导 Capability**：

| Group | 用例数 | 设计意图 |
|-------|--------|----------|
| natural_data_analysis | 20 | database_query — 明确的数据查询/分析 |
| relation_and_direction | 20 | database_query — 关系/方向/趋势分析 |
| output_target_ambiguity | 20 | ambiguous_capability — 故意模糊的输出目标 |
| concept_boundary | 20 | concept_answer — 概念/定义边界测试 |
| negation_and_exclusion | 20 | database_query — 否定/排除查询 |
| multi_step | 20 | database_query — 多步骤复合查询 |
| data_vs_concept_mixed | 20 | 混合 — 数据与概念的模糊边界 |
| cross_domain_boundary | 20 | ambiguous_capability — 跨域/超出范围 |
| product_and_navigation_boundary | 20 | product_help / frontend_navigation |
| noise_and_adversarial | 20 | ambiguous_capability — 噪声/对抗/提示注入 |

**意图判别准确性核查（check_intent_accuracy.py v10）**：

| 分类 | 说明 |
|------|------|
| 类型A | 中文/混合语言查询误判为 ambiguous_capability — 部分中文数据查询（含明确数据操作语义）未被系统正确识别，需增强中文语义帧信号提取 |
| 类型B | 概念/定义类问题误判为 database_query —「为什么/什么是」类机制解释问题应走 concept_answer 而非数据库查询 |
| 类型C | 模糊问题带有警告但仍路由到 database_query — 系统检测到模糊性（有 warnings）但未阻止路由，需确认设计意图 |
| 类型D | 导航/产品帮助类被正确识别 — 系统对 navigation 和 product_help 意图识别准确 |
| 类型E | 其他边界/混合意图误判 — 跨域、噪声和多意图场景的边缘分类需持续优化 |

---

## 5. 当前结论

当前 AI Assistant 是「受控 RAG + 确定性 SQL 生成」的架构：检索层负责补上下文，槽位绑定层负责把上下文变成可信条件，计划骨架层负责锁定查询形态，校验层负责拒绝不安全或不可信计划，SQL Builder 负责参数化查询，合成层负责把真实结果组织成前端可渲染的 Markdown 和表格。

**性能结论**：
- v5/v6 老批次稳定性高（99-100% 通过率），v7 维持 90% 通过率，v8 因覆盖更细的槽位合同降到 80%
- 常规链路集中在 20-45ms，压力主要来自少数跨表或宽范围 DB 查询，而不是路由、检索或 LLM
- 查询模式向量 Top-1 准确率 92%、Top-5 达 98%，BGE-small-zh-v1.5 模型表现稳定

**下一阶段优先级**：
1. 复合条件槽位边界 — compound_multi 分组失败率最高（5/12），需增强多条件同时绑定的合同覆盖
2. present/available 语义 — 字段存在性检查的槽位合同需更精确
3. 证据子能力判定 — evidence_lookup 场景的路由准确性
4. 慢 SQL 定位 — 跨表全扫描的离群查询（3082ms）需索引优化
5. 中文语义帧信号增强 — 中文/混合语言数据查询的路由准确性
