# Evidence Query / Research Runtime（工作流 B）

本模块把主线 A 已发布的事实图转换为带来源、实验上下文和命中路径的证据，并保存单次研究的请求、预算和 Workspace。主线 C 应依赖公开契约与 ResearchRunView，不直接操作事实图或研究内部表。

## 边界

- `backend/services/research_runtime/`：契约、固定模板、只读 provider、查询工具与顺序研究运行时。
- `backend/backend_operator/research_repository.py`：PostgreSQL `research_runs` / `research_requests`，JSONB 状态、请求镜像和事务锁。
- `backend/api/research_routes.py`：Reader session 下的研究接口。
- 主线 A 的 `fact_graph_publications` 指向当前发布版本；历史构建不参与查询。B 不写事实图，不接受 SQL、Cypher 或生成的路径。

当前 HTTP 身份沿用 Reader 的 `X-AI-Article-Search-Session`。匿名请求必须同时满足 session 匹配与 `user_id IS NULL`；请求 JSON 不能声明其他用户的身份。跨论文召回只读取当前身份可访问的 submission，以及已发布的公共数据库记录图。

## 固定模板

| 模板 | 起点类型 | 目标类型 |
| --- | --- | --- |
| `entry_to_variants_v1` | document、paper_entry | evidence_variant |
| `gene_to_variants_v1` | gene、paper_entry、database_record | evidence_variant |
| `variant_to_context_v1` | evidence_variant、database_record | condition、outcome |
| `variant_to_sources_v1` | evidence_variant、outcome | source |
| `variant_to_records_v1` | evidence_variant、gene、taxon | database_record |

公开 ObjectRef 使用 `paper_entry` / `evidence_variant` / `database_record`；provider 适配主线 A 内部的 `entry` / `variant` / `record`。输入限定模板、逻辑字段、运算符、锚点组合及分页范围，未知能力返回结构化错误。`step` 仅能从当前 Workspace 已知的锚点或子图继续查询；`reseed` 可重新选择有权读取的已发布节点。

## 执行与恢复

每个 run 顺序执行，持久化层对 run 加事务行锁。Workspace 追加查询记录、Evidence Unit 和子图，并推进 revision；先前返回的 Evidence Unit 保持原值。恢复从已提交 JSONB 状态继续，不重新生成历史证据。

首期在显式推进请求中执行研究工作；运行时提供可注入的 Agent / tool handler。尚未接入的科学分析能力返回明确错误，不生成占位结论。取消在两个请求之间生效；正在执行的同步调用结束后，取消请求获得锁并阻止后续工作。它不提供强制中断外部调用的能力。

预算默认值如下，可由服务端环境变量调整。客户端不能通过声明预算或成本提高服务端限额。

| 环境变量 | 默认值 |
| --- | ---: |
| `AI_READER_RESEARCH_MAX_AGENT_CALLS` | 12 |
| `AI_READER_RESEARCH_MAX_GRAPH_QUERIES` | 20 |
| `AI_READER_RESEARCH_MAX_EVIDENCE_UNITS` | 200 |
| `AI_READER_RESEARCH_MAX_TOOL_CALLS` | 10 |

预算耗尽时保存已获得证据和停止原因。同一 run 的重复终态请求复用结果，不重复消耗预算。失败依赖不会被当作成功证据。

## HTTP 调用

所有路径以下列前缀开始：`/api/AI_article_search`。请求带 `X-AI-Article-Search-Session`；POST 使用 JSON 对象。

| 方法与路径 | 行为 |
| --- | --- |
| `POST /tasks/{submission_id}/research-runs` | 创建 run；根论文必须属于当前 session 且已有已发布图 |
| `GET /research-runs/{run_id}` | 读取 ResearchRunView |
| `GET /research-runs/{run_id}/state` | 恢复所需的完整持久化视图 |
| `GET /research-runs/{run_id}/events?after=0` | 最多 200 个事件，返回 `next_offset`、`total_count`、`truncated`、`out_of_range` |
| `POST /research-runs/{run_id}/requests` | 提交 `{"request": ResearchRequest}` |
| `POST /research-runs/{run_id}/advance` | 执行下一个依赖已满足的请求，最多一个 |
| `POST /research-runs/{run_id}/resume` | 与 advance 相同，用于恢复后继续执行 |
| `POST /research-runs/{run_id}/cancel` | 保存取消状态和已有证据 |

创建成功返回 201。不可访问的 run / submission 返回 404，不区分不存在和不属于当前身份；根图未发布返回 409；非法请求返回 400。Graph Query 的不支持请求在运行结果中使用 `unsupported_query`，不执行 provider。

例如，先创建 run，从返回的 `workspace.root_document_id` 获取根锚点，将下面的 `run:…` 和 `document:…` 替换为实际返回值，再提交请求并调用 advance。

```json
{
  "request": {
    "request_id": "req:first-query",
    "run_id": "run:…",
    "source_agent": "agent_1",
    "target": "graph",
    "request_type": "graph_query",
    "intent": {
      "intent_id": "qi:first-query",
      "run_id": "run:…",
      "anchor_refs": [{"object_type": "document", "object_id": "document:…"}],
      "strategy": "reseed",
      "target_type": "evidence_variant",
      "path_template_id": "entry_to_variants_v1",
      "scope": [{"field_concept": "rna_type", "operator": "eq", "value": "dsRNA"}],
      "limit": 20,
      "offset": 0
    }
  }
}
```

查询分页使用 `offset` / `limit`，默认 20、最多 200。`total_count=0` 表示没有匹配；已有匹配但偏移越界由 `page_status=page_out_of_range` 表达。`truncated` 表示本页未包含全部匹配（包括之前的页）；`has_more` 表示本页之后还有匹配。不把越界描述成数据库为空。

图查询去重使用执行语义的 canonical JSON SHA-256：排除 intent/run ID、goal、requested_by、caused_by_ref 等追踪字段，规范化无序锚点和 AND scope，保留模板版本、strategy、分页和所有影响匹配的条件。这是文档中“canonical intent”的具体约定，避免同一查询因新生成 intent ID 而重复收费。Agent 请求按 request_type / caused_by_ref / 排序后的 input_refs 去重；工具按名称、版本和 canonical inputs 去重。去重仅在当前 run 内成立。

真实 provider 首期将授权的已发布快照读入内存后执行固定路径；查询结果受 limit 和预算约束，但读入图的规模尚未由数据库端分页限制。大规模部署前应在保持公开契约不变的前提下，把固定路径下推为数据库查询。

## 验证原则

单元测试覆盖五个模板、范围校验、分页、来源和上下文、预算、去重、依赖、取消及 session 隔离。真实 PostgreSQL 集成测试使用随机私有 schema，在测试结束时回滚所有 DDL 和数据，不改动已有研究或事实图数据。

测试入口：`python -m pytest -q tests/backend/test_research_query.py tests/backend/test_research_runtime.py tests/backend/test_research_api.py tests/backend/test_research_repository.py`。设置 `RUN_RESEARCH_POSTGRES_TESTS=1` 后运行 `tests/backend/test_research_postgres.py`，验证真实发布图的 reseed/step、分页、保存/恢复、取消、预算和权限。数据库连接复用 backend 环境配置。

## 给主线 C 的交付物

- `docs/contracts/research_runtime/`：EvidenceQueryIntent、EvidenceUnit、EvidenceWorkspace、EvidenceExpansionResult、ResearchRequest、ResearchRunView JSON Schema，以及错误码和停止原因。
- `tests/fixtures/research_runtime/ResearchRunView.json`：含完整证据、来源、请求结果和 Workspace 历史的成功运行示例。
- `backend/services/research_runtime/fixtures.py`：固定 node/edge/source fixtures。
- `MockGraphProvider`：与真实 provider 相同的只读查询接口；可模拟 empty、source_missing、owner_mismatch 和 provider failure，分页参数模拟 truncated，非法模板模拟 unsupported_query。

运行 `python scripts/maintenance/export_research_contracts.py` 可从代码重新导出契约与完成示例。示例时间戳固定，便于比较变更；示例数据是 mock，不是科学结论。

查询 ID 与去重 key 分开：查询 ID 包含 run/intent 身份，Evidence Unit 引用具体执行；重复请求通过 `duplicate_of` 和 `result_refs` 复用原结果。每次实际查询（包括被拒绝的查询）追加完整 intent、分页状态和错误信息，便于恢复后审计。

当前实现已经接入主线 A 的实际发布表，但依赖这些主线 A 文件一同交付。服务首次使用研究存储时创建研究表；此任务的数据库验证仅在私有 schema 内执行，未发布或重启生产服务。外部 Agent/tool 的恢复执行可能重试，处理器必须以 request_id 保证外部操作幂等。

证据归属规则：召回路径只解释“为什么找到”，不赋予实验结果的所有权。跨论文目标变体仅使用其自身来源；数据库记录仅在存在自己的 `DB_RECORD_PROJECTS_VARIANT` 边时附带对应变体上下文，否则返回自己的记录字段及行来源。共享 source 不任意归属于某个变体。

## 本次验收记录（2026-09-07）

- 完整 `tests/backend`（启用 `RUN_RESEARCH_POSTGRES_TESTS=1`）：402 passed，6 skipped，28 subtests passed。跳过项为另行 opt-in 的主线 A PostgreSQL 测试。
- B 查询层：59 项通过；B 真实 PostgreSQL 集成：6 项通过，测试结束所有私有 schema 均回滚。
- 六份导出 JSON Schema、错误/停止原因清单及完整 ResearchRunView 示例校验通过。
- Flask 应用导入成功，8 个研究路由均已注册。
- 完成判据已覆盖：同一注册模板分别在 mock 与真实发布图上完成 reseed/step，完整证据/上下文/来源/子图/分页返回，API 保存、读取、恢复、取消及预算终止。
