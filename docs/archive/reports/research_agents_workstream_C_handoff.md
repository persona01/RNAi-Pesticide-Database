# 工作流 C 交接记录：三 Agent、Assistant 图查询与研究前端

日期：2026-09-07

## 2026-09-08 补完（取代下文历史默认行为）

生产 API 现使用 `build_model_handlers()`，直接复用既有 `V16LlmGateway` 的模型/API 配置；只有显式 MockGraphProvider 或注入 handler 才走演示实现。模型只生成现有 Content 草案及 ResearchRequest 声明；服务端分配对象 ID、修订、请求身份与预算。独立假设使用不同身份，修订必须基于明确的当前输入版本。

生产调度不再固定两轮：图扩展只读取 Organization.query_intents，其余请求来自 AgentOutput.requests；图/工具成功后回到请求者，由模型决定继续或停止。run 是预算/时间/状态权威；工具内容只存完成请求，研究对象只存共享对象历史，其他均为读取投影或兼容索引。外检/计算结论通过 EvidenceStatement.source_refs 引用已完成结果，不冒充 Evidence Unit。

证据网络改为保存和展示实际查询节点/有向边，按既有 build_id 区分版本，不重新查当前图或推断边；仅旧 ID-only 运行保留兼容展示。公开接口始终返回受控 ResearchRunView，不返回内部运行快照。

本轮不新增或修改测试/fixture。合同导出脚本新增 `--schemas-only`，可更新由模型自动派生的 schema 而不重写旧样例。完整补完验证记录见 `docs/ai_reader_AC_completion.md`。

工作流 C 已在主线 B 的 `ResearchRuntime` / `ResearchRequest` 之上完成一条可恢复的研究闭环。默认 Agent 是可复现的保守实现：只组织已发布 Evidence Unit、做带引用的描述性比较，并生成带不确定性的假设、研究方向和优化设计。Agent revision 保存在 Shared Research State；Fact Graph 仍由主线 A 管理，C 不写入事实图。

## 已交付

### 阶段 D 指定补完：第 1、3、4、5 项（2026-09-08）

- 外检按既有 requested_fields 检查每个来源，缺字段使用既有 limitations 说明并返回 partial；标题/元数据不满足摘要或全文请求，没有新增全文抓取。
- 已完成局部比对的命中行通过同一授权图视图验证，复用 `record:{category}:{row_id}` 和 `subject_ref`；仅存在且可见的事实可交给 Agent 1 重新播种。没有生成事实、证据单元或新的身份系统。图不可用时保留计算结果并说明不能作为图锚点。
- 设计的 tool_result_refs 只接受真实完成的科学计算回执，与分析引用复用同一检查函数；研究问题、普通对象、待执行/失败请求不能冒充计算结果。
- current_anchor_refs 直接记录最近成功/空结果查询的输入锚点；查询快照保留实际锚点，包括没有返回证据时。前端派生当前版本的 is_anchor 标记，橙色锚点环与绿色证据选择独立；失败查询保留原锚点。不增加第二份可变锚点状态。
- 第 2 项（参考数据版本、工具版本统一、外检去重）未修改；测试与 fixture 未新增或修改。

本次验证：`research_c_core + research_b_core + v16_graph`：181 passed、1 failed，退出码 1；唯一失败仍为 B 按旧 `variant` 节点名计算期望值。前端 ResearchRun/Reader adapter 20 passed，退出码 0；相关静态检查及生产构建退出码 0。内存贯通验证实际局部比对 → 设计 → Agent 1 → 新锚点查询，另验证未发布/无权限命中、图失败保留计算、错误设计引用拒绝、空结果锚点展示。没有运行全量测试；无数据库 schema/SQL/写入语义变更，本轮未选 PostgreSQL 组。没有执行生产数据写入或实际模型/外检网络调用。

- `backend/services/research_agents/`：严格的 `ResearchObject`、`AgentOutput`、Agent 角色边界、append-only revision、引用完整性和 Shared Research State 索引。
- `backend/api/research_routes.py`：`/agents/start`、`/agents/requests`、`/view`，以及现有读取、推进、取消路径的公开投影。所有路径继续使用 Reader session；事件日志也只返回固定审计字段。
- `backend/services/v16/`：`graph_evidence_query` 的冻结参数、注册路径、Compiler 拒绝任意 SQL/Cypher、受限公共发布图执行、不可变 `EvidenceItem.facts`，并继续走 Judge → AnswerPacket → Composer。
- `backend/services/research_agents/tools.py`：`local_sequence_alignment` 的 Smith–Waterman 仿射 gap 实现；保留行来源、坐标、比对串和 `project_approximation` E-value 标记，不声称 BLAST 或脱靶证明。外部检索仅允许 PubMed/Crossref 官方端点，结果作为 external source 保存，不写 Fact Graph。
- `src/components/Research/` 与 `src/pages/ResearchRunPage.vue`：ResearchRunView 单一数据源、证据网络、来源定位、比较分析、假设/方向/设计、工具结果、限制和停止原因。路由为 `/research/:runId?`，演示页明确标注为冻结 mock 数据。
- `docs/contracts/research_agents/ResearchRunView.schema.json`、Agent schemas 和 `tests/fixtures/research_agents/`：公开前端合同、ResearchRequest 示例和可复现完成闭环。

## 调度闭环

`/agents/start` 创建用户 ResearchQuestion 并排入图查询；后续推进顺序为：图查询 → Agent 1 证据组织 → Agent 2 比较 → Agent 3 假设/方向/设计 → Agent 1 反馈组织 → Agent 2 修订比较 → Agent 3 修订假设/设计。队列、依赖、预算、恢复、去重和终止状态均由主线 B runtime 负责。Agent 请求必须有 `caused_by_ref`、`input_refs`，等待执行时 `result_refs` 为空，成功后只引用已发布 revision 或工具结果。

## 验证记录

- `python -m pytest tests/backend -q`：完成后端单元/API 回归。
- `python -m pytest tests/backend/test_research_agents.py tests/backend/test_research_agents_api.py tests/backend/test_research_agent_tools.py tests/backend/test_v16_graph_evidence.py -q`：C、工具与 V16 图查询专项回归。
- `RUN_RESEARCH_POSTGRES_TESTS=1 python -m pytest tests/backend/test_research_postgres.py -q`：真实研究存储、发布图权限、恢复、取消和预算回归（数据库可用时执行）。
- `npm test -- --run`、`npm run build`：前端合同与构建通过。
- `npx eslint -c eslint.config.js src/components/Research src/contracts/researchRun.js src/pages/ResearchRunPage.vue src/router/routes.js src/layouts/MainLayout.vue`：前端静态检查通过。
- `python scripts/contracts/generate_ai_contract_schemas.py --check`：现有 AI 合同生成检查通过。

外部检索适配器的真实网络失败会如实返回失败/未完成限制；本交付使用 transport mock 验证 PubMed/Crossref 解析。浏览器端到端交互未作为单元构建的一部分运行，前端页面由合同测试和生产构建验证。

## 交接边界

主线 B 继续提供 `EvidenceWorkspace`、`EvidenceUnit`、`EvidenceExpansionResult`、`ResearchRequest` 状态语义和研究存储；主线 A 继续提供已发布 Fact Graph、source ObjectRef 和精度/验证语义。后续接入真实 LLM 时，只需替换 Agent handler，并保持 `AgentOutput`、引用校验、公开 ResearchRunView 和预算/停止合同不变。
