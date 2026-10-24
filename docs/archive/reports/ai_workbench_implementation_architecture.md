# RNA 农药 AI 工作台：前后端具体修改架构

日期：2026-09-14。状态：待实施的修改规范，已核对当前工作树源码；本次仅新增本文档。

## 1. 本次决定与交付边界

采用统一 AI 工作台入口，复用 AI Reader 的论文提取能力和 Assistant 的 V16 证据分析流程。工作台保存论文、序列、表格、文字及各自挂载的请求，让用户选择本次参与分析的材料与请求，最终只形成两类科研结果：**数据提取**和**分析报告**。

核心科研用途是：将用户材料与数据库中有实验依据的阳性案例放在同一比较范围内，发现与 RNA 农药靶标、脱靶、递送和药效有关的联系、条件差异及证据不足之处，给出有依据的后续分析建议。四个方面是可用的分析维度，不是每次必须填满的四份报告。

本轮实现范围固定如下：

- 一个工作台页面，材料列表、局部请求、两类结果、证据侧栏；支持材料和报告重新打开。
- PDF 沿用 Reader；文字、FASTA/纯序列、CSV/TSV/XLSX 转成可保存、可定位的材料。
- 一个报告生成流程；同一工作台一次生成一份报告，允许保留多份历史报告。
- “阳性案例参照”提供列表和可拖拽的弹性网络图，并与报告、证据详情双向联动。
- 复用现有 SSE、数据库查询、事实图、来源定位和序列比对代码；补齐材料授权、工具接入和结构化报告。

本轮不引入微调、新的多智能体角色体系、通用工作流编排器、自由窗口管理器或新的后台报告队列。已归档的 `research_agents` 和 research runtime 不作为依赖恢复。图的交互、报告生成和材料记忆均应直接服务上述 RNA 农药分析任务。

## 2. 已核实的现状与缺口

以下路径相对仓库根目录；“现有”表示源码中已存在，不代表本次实际运行通过。

| 链路 | 现有实现 | 本轮必须补齐 |
| --- | --- | --- |
| 页面入口 | `src/router/routes.js`：`/AI_article_search`、`/assistant` 两页；`/reference-extraction` 重定向 Reader | 增加 `/ai-workbench`；统一导航，旧地址保持可访问 |
| 导航与浮窗 | `src/layouts/MainLayout.vue`：两入口及全布局 ChatWidget | 导航显示 AI 工作台；工作台内隐藏重复 ChatWidget |
| API 前缀 | `src/api/api.js` 的 Axios 使用 `/api`；开发代理保留此前缀，8100 → 5000 | 新 Axios 方法使用 `/ai/workspaces`，不能再次拼接 `/api`；原生 fetch 使用完整 `/api/...` |
| Reader | `/api/AI_article_search/extract` 上传 PDF；`/tasks/{id}` 查询；`/tasks/{id}/cancel` 取消 | 保存 submission 引用；补授权材料读取及重新打开 PDF 的来源接口 |
| Reader 身份 | `X-AI-Article-Search-Session`；匿名记录按 `id + session_id + user_id IS NULL` 查询 | 工作台沿用此请求者身份；不能拿 Assistant session_id 代替材料授权 |
| Reader 结果 | task 的 `data` 来自 `result_json` 的公开投影；内部实体及事实图另行持久化 | 分析端从已授权的服务器实体/事实图读证据，不能将展示表格当完整事实 |
| Assistant | `POST /api/ai/chat/stream` 接收 messages/session_id；V16 入口主要读取最后一条 content | 增加可选工作台报告引用，由服务端恢复材料、局部请求和输入范围 |
| Assistant 历史 | `useAssistantSessions.js` 使用 localStorage；各 composable 实例独立 | 新工作台独立保存材料/请求；不能把聊天历史直接当共享材料库 |
| 图查询 | V16 `graph_evidence_query` 固定为公开证据，`authorized_submission_ids=()` | 保留这个边界；单独新增受工作台授权约束的材料证据工具 |
| 图组件 | `EvidenceNetwork.vue` 已有节点/边及证据点击协议，但当前为静态椭圆 SVG，尚未接入页面 | 改为力导向布局，加入拖拽、缩放、详情与报告联动 |
| 序列计算 | `/api/blastn` 实际调用 Smith–Waterman；当前没有对应 V16 工具 | 抽出可直接调用的检索服务；记录真实算法、参数和比对范围 |

Reader 当前完成后清空 `currentTaskId`，只在页面内保留结果；工作台必须另存材料的 `submission_id`。旧 Reader 的 `pagehide/beforeunload` 会尝试取消任务，组件卸载本身只停止轮询、移除监听；工作台不能直接继承关页取消策略。

现有 V16 会根据问题和需求指纹恢复部分执行证据，但这不等于支持不同材料集合的长期记忆。第一版报告每次从本次输入快照建立独立分析状态，避免旧材料证据混入新选择范围。

## 3. 总体链路

```mermaid
flowchart TD
    UI[统一工作台：材料、局部请求、本次选择] --> WS[工作台 API：保存材料与请求]
    UI --> RD[已有 Reader：上传、提取、状态查询]
    RD --> STORE[Reader 实体与事实图]
    WS --> SNAP[创建报告：校验授权并固定输入快照]
    SNAP --> SSE[已有 Assistant SSE：附报告引用]
    SSE --> V16[V16：按需求选择工具并根据证据调整]
    V16 --> MT[新增材料证据工具]
    MT --> STORE
    MT --> INPUT[保存的文字、序列、表格]
    V16 --> DB[已有公开数据库与图查询]
    V16 --> CALC[序列比较与表格摘要工具]
    V16 --> J[沿用证据审查与 Evidence Use]
    J --> C[沿用 Composer：报告格式输出]
    C --> REPORT[保存报告、引用证据与关系图]
    REPORT --> UI
```

图中是数据依赖，不是要求 agent 按“靶标→脱靶→递送→药效”机械执行。V16 可以先检索，再发现需要比对序列、追查实验条件或读取另一份已选材料；每次工具调用都必须服务实际分析需求。

前端只声明“选了哪些材料、请求是什么、要查看什么”。后端负责授权、提取事实、比较计算、证据审查及图关系生成。前端不能自行推断科学关系后再让模型背书。

## 4. 前端设计与交互

### 4.1 页面组成

新增 `src/pages/Tools/AnalysisWorkbenchPage.vue`，桌面采用以下布局；窄屏将材料区和证据区折叠为抽屉。

```text
┌ 工作台名称 / 保存状态 / 历史报告 ─────────────────────────────────┐
│ 材料与局部请求      │ 数据提取 | 分析报告          │ 证据详情（按需） │
│ □ 论文 A           │ 当前材料的提取表/PDF         │ 来源位置         │
│   □ 请求 A1        │ 或五部分分析报告             │ 实验条件与结果   │
│ □ 序列 B           │                            │ 比对/计算记录    │
│   □ 请求 B1        │ 阳性参照：[列表 | 网络图]    │ 支持哪些结论     │
│ □ 表格 C           │                            │ [加入下次对照]   │
├────────────────────┴────────────────────────────┴─────────────────┤
│ 本次材料/请求标签；补充总请求；添加材料；[提取数据] [生成分析报告]    │
└──────────────────────────────────────────────────────────────────┘
```

材料默认包含名称、类型、状态、来源、局部请求和选择框。每份材料允许多个请求；请求独立于文件内容，编辑请求不触发重新提取 PDF。文字可作为材料，也可作为针对其他材料的请求，两者由用户的添加动作决定。

必须区分三个状态：

1. **已保存**：材料存在工作台中，刷新后可重新打开。
2. **本次已选**：允许参与下一份报告；未选材料不自动加入上下文。
3. **当前查看**：切换预览对象，不改变本次分析范围。

选择局部请求时自动选中其所属材料；取消材料选择时同时取消所属请求。可以只选材料而不启用局部请求，此时使用总请求。只有总请求时也允许进行数据库参照分析，但不能宣称已经分析了未提供的序列或实验。

“提取数据”作用于选中的、尚需提取的材料；已有提取结果直接展示，重新提取需要明确操作。“生成分析报告”先显示将使用的材料/请求标签；若选中 PDF 尚未完成提取，则说明待完成项并阻止本次启动，不静默漏掉该材料。

### 4.2 组件与状态归属

| 文件 | 修改方式 | 责任 |
| --- | --- | --- |
| `src/pages/Tools/AnalysisWorkbenchPage.vue` | 新增 | 组合工作台布局、选择范围、结果切换，不承载分析算法 |
| `src/stores/analysisWorkbench.js` | 新增 Pinia store | 工作台状态、保存、材料/请求选择、报告列表、当前报告、运行状态 |
| `src/api/workbench.js` | 新增 | 工作台读写、创建/读取报告；沿用已有 Axios 实例 |
| `src/components/AIWorkbench/MaterialPanel.vue` | 新增 | 材料卡、局部请求、选择及导入；复用上传和 PDF 预览能力 |
| `src/components/AIWorkbench/AnalysisReport.vue` | 新增 | 五部分报告、引用点击、网络/列表切换及展开 |
| `src/components/AIWorkbench/EvidenceDrawer.vue` | 新增 | 来源、条件、计算信息、被支持结论和显式加入对照 |
| `src/composables/useReaderTask.js` | 新增 | 从 Reader 页面抽出任务查询逻辑，区分轮询 ID 与持久 submission 引用 |
| `src/composables/useAiChatStream.js` | 小幅扩展 | 可选工作台上下文和请求 header；保留无上下文的聊天行为及 SSE 解析 |
| `src/components/DataAssociation/EvidenceNetwork.vue` | 修改 | 保留证据联动协议；增加力导向、拖拽、缩放、对象点击 |
| `src/components/DataAssociation/EvidenceValue.vue` | 修改 | 修正遗留递归组件名 `ResearchValue`，保留来源与条件展示 |
| `src/router/routes.js`、`src/layouts/MainLayout.vue` | 修改 | 新入口与导航；工作台内隐藏 ChatWidget |

复用 `AIArticleSearchUploader.vue`、`AIArticleSearchResultTable.vue`、`aiReaderResultAdapter.js` 和现有 PDF viewer；工作台通过外层编排接住 `task-queued` 等事件。旧 `DocumentExtractionPage.vue` 和 `AssistantPage.vue` 第一版继续可通过旧地址访问；不自动迁移或覆盖旧 Assistant localStorage。

`useAssistantSessions.js` 不扩充为材料存储。新工作台只在 localStorage 保存最后工作台 ID、界面偏好和图布局；服务器是已保存材料、请求和报告的事实来源。未保存编辑必须有可见提示，不能假装刷新后可恢复。

### 4.3 挂起与重新打开

- 切换材料、结果标签、证据抽屉，不销毁活跃任务，不触发重新分析。
- Reader 是已有后台任务：工作台关闭后继续处理；重新打开凭保存的 submission ID 查询。取消由用户显式点击触发。
- 报告第一版继续采用现有 HTTP SSE 生命周期：在工作台内部切换面板可继续；刷新、离开工作台或断线后可能中断，不能宣传为可离线续跑的后台任务。
- 保存“运行中”状态不等于支持续跑。重新打开先读报告：已完成则恢复；已中断则提示重新生成，保留此前成功报告。
- 修改材料/请求后，历史报告显示“基于较早输入”；只有影响已选内容的更改才标记，改标题或拖动图不应误判。已有报告内容不被新输入静默改写。

## 5. 两类结果及报告结构

### 5.1 数据提取

| 材料 | 第一版输出 | 来源定位 |
| --- | --- | --- |
| PDF | 原 Reader 提取记录及复核状态 | submission、entry、variant、页码/段落/图表定位；缺失位置明确显示 |
| 序列 | 序列记录、长度、字符校验、明确分母的 GC、用户提供的物种/基因标签 | material、FASTA record、序列区间 |
| 表格 | 列名、原始单元格、类型候选、用户确认的领域列映射 | material、sheet、原始行列坐标 |
| 文字 | 原文片段、用户明确给出的标签 | material、文本区间 |

文字第一版不另建通用 LLM 结构化抽取流程；未经验证的物种/基因描述仍标为用户提供。表格数值解析同时保留原值和单位，不能按列名猜测剂量单位或把空值改成零。序列规范化保留原始输入和转换记录；U/T 转换仅用于声明过的比较，歧义字符不能当作确定匹配。

### 5.2 分析报告：固定五部分

| 部分 | 必须包含的内容 | 用户应能作出的判断 |
| --- | --- | --- |
| 1. 分析对象与关键结论 | 本次材料和局部请求、研究对象、使用范围；最有依据的结论及未解决问题 | 这份报告分析了什么，哪些问题还没有答案 |
| 2. 阳性案例参照 | 案例出处、阳性依据、与输入的具体联系、实验条件/结果、可比之处与关键差异；列表和网络图 | 为什么引用这个成功案例，其结论能否用于当前对象 |
| 3. 联合分析发现 | 由材料与案例共同得到的联系、差异或互补性；支持证据、计算方法、成立条件、适用边界 | 交叉分析新增了什么信息，而不是又做一遍论文摘要 |
| 4. 设计与研究启示 | 最多三条条件性建议，每条绑定发现、待解决问题、适合的分析方法及该方法能区分的结果 | 下一步应优先弄清什么，以及结果如何影响判断 |
| 5. 方法、证据与限制 | 实际执行工具、版本/参数、检索范围与日期、可追溯来源、缺失字段、未执行方法、无法支持的外推 | 哪些结论来自实验，哪些来自计算，哪些仍是假设 |

每条联合发现至少包含：`id`、`statement`、`claim_type`、`domains`、`material_ids`、`request_ids`、`evidence_unit_ids`、`conditions`、`limitations`。`claim_type` 取 `reported_result / computed_relation / hypothesis`；一条发现混合多个层次时拆开表述。

四个 RNA 农药维度按实际证据使用：靶标关注物种/基因/片段及效应的对应；脱靶关注非靶标对象、比较范围和证据性质；递送关注材料、施用方式和实验条件；药效关注终点、剂量、时间与对照。报告不能将“本次没找到记录”写成“生物学上不存在”，也不能将“证据薄弱”直接写成“药效弱”。

阳性案例在**具体实验条件与终点**上成立。现有结构校验状态 `validated` 不自动等于药效真阳性；沿用数据库已有的人工确认依据，缺少确认字段时记录可核查的实验来源、结果和判定依据，并显示“文献报告/待核对”。不能为了填满参照列表，将任意检索命中升级成已确认阳性。

阳性数据能支持有条件的成功经验参照；仅凭阳性集合不生成成功概率、失败风险概率或跨研究的通用效能排名。序列相似性支持片段关系判断，不能单独证明跨物种有效、真实脱靶或递送可迁移。

允许报告返回已支持的部分结果，并明确未覆盖的问题。没有可靠参照时第二部分显示检索范围与缺口，第四部分可为空；不强行凑出三个研究方向。

## 6. 保存模型：新增两张表

使用 PostgreSQL 两张增量表；沿用现有数据库连接和版本化初始化/迁移方式，迁移单独执行，不在普通读取请求中建表。Reader 文件、实体、事实图继续留在原表，不复制整份内部表示到工作台。

| 表 | 字段 | 说明 |
| --- | --- | --- |
| `ai_workspaces` | `id` UUID PK、`owner_session_id`、`title`、`revision`、`state_json` JSONB、`created_at`、`updated_at` | 当前材料/请求与默认选择；按 owner 和更新时间索引 |
| `ai_analysis_reports` | `id` UUID PK、`workspace_id` FK、`status`、`input_snapshot_json`、`result_json`、`error_json`、`created_at`、`started_at`、`finished_at`、`deadline_at` | 一次报告运行及结果；按 workspace 和创建时间索引 |

`state_json` 是有 Pydantic 约束的对象，不是任意前端缓存。最小结构如下，示例 ID 仅说明契约：

```json
{
  "schema_version": "ai-workspace/1",
  "materials": [
    {"id": "m1", "kind": "paper", "title": "论文 A", "source": {"submission_id": 123}},
    {"id": "m2", "kind": "sequence", "title": "序列 B", "source": {"format": "fasta", "raw_text": ">B\nACGUACGU"}}
  ],
  "requests": [
    {"id": "q1", "material_id": "m1", "text": "寻找与序列 B 可比较的阳性案例"},
    {"id": "q2", "material_id": "m2", "text": "分析命中片段的关系及解释边界"}
  ],
  "selection": {"material_ids": ["m1", "m2"], "request_ids": ["q1", "q2"]}
}
```

- 材料还可为 `text`、`table`、`database_case`。表格 source 保存 sheet 名、列名、原始单元格及行列位置；数据库案例保存服务器可验证的记录/变体引用。“加入对照”生成这一类材料，不伪装成用户上传文件。
- 保存时服务器计算内容 hash、校验引用归属，并产生可展示的规范化信息。客户端不能提交“已接受证据”“已确认阳性”或服务器文件路径。
- 用 `expected_revision` 做单次乐观并发检查；冲突返回 409，保留本地编辑并提示重载。第一版不做多人协同编辑或复杂补丁合并。
- 输入快照保存总请求、选中的局部请求全文、材料 ID/hash、必要的规范化输入、Reader submission/结果版本、目标字段映射；因此之后编辑工作台不会改变报告。
- 结果保存本次实际使用的证据内容、来源定位、工具参数和引用时间，而不只存随时可能变化的数据库行 ID。只保存用于报告的有界内容，不复制整个数据库。
- 不复用 `services/data_association/contracts.py` 的 `EvidenceWorkspace` 来充当界面工作台；它是证据查询工作区，生命周期和用户材料库不同。通过报告图适配器复用其展示字段即可。

表格第一版支持一个选定工作表，复用已有 PapaParse/xlsx；原始上传表格保留在本地时，界面不能承诺重新下载原文件，但服务器保存的单元格内容应可恢复。复杂公式只读取已存结果，不执行公式或宏。缺少领域列映射时仍可预览，相关比较需标记无法执行。

## 7. HTTP 与 SSE 接口

### 7.1 新增工作台接口

新增 `backend/api/ai_workbench_routes.py`，在 `backend/app.py` 以 `/api/ai` 注册。以下写的是浏览器实际 URL。

所有工作台读写、报告读取及报告模式 SSE 都要求 `X-AI-Article-Search-Session`；从现有 `aiArticleSearchSession.js` 获取。它沿用当前匿名会话的访问能力，不提供跨设备登录功能，也不得当作可公开分享的工作台 ID。

| 方法与路径 | 请求/返回 | 行为 |
| --- | --- | --- |
| `POST /api/ai/workspaces` | `{title}` → `{id, revision, state}` | 创建空工作台，201 |
| `GET /api/ai/workspaces` | 返回当前请求者的工作台摘要列表 | 按更新时间分页，不返回所有人的记录 |
| `GET /api/ai/workspaces/{id}` | 工作台状态及历史报告摘要 | 校验 owner；不存在或非本人统一 404 |
| `PUT /api/ai/workspaces/{id}` | `{expected_revision, title, state}` → 保存后的规范状态 | 校验 material/request 引用、Reader 所有权与类型/大小；冲突 409 |
| `POST /api/ai/workspaces/{id}/reports` | `{expected_revision, material_ids, request_ids, question}` → `{report_id, status: "pending"}` | 201；创建输入快照，不在这个请求中调用模型 |
| `GET /api/ai/workspaces/{id}/reports/{report_id}` | 状态；完成时含 report、evidence、network | 同时核对报告归属于该工作台和该请求者 |

报告创建时不接受前端传入的模型“分析事实”；只接受引用、选择范围和请求。request 必须属于选中的 material；所有选中 PDF 必须已完成可用提取，否则 409 并列出待完成材料。非法序列/表格字段返回 422，超过限制返回 413。无上传材料但存在总请求可进入公开数据库参照分析。

新增 `GET /api/AI_article_search/tasks/{id}/source`，先复用 `get_submission_for_requester()`，再从服务器保存的位置发送 PDF；禁止接收任意文件路径。前端使用带会话 header 的请求读取 blob，再交给现有 viewer，结束时释放临时 URL。来源文件已不存在时保留已保存证据并提示无法打开原 PDF。

### 7.2 扩展已有 SSE，不另建第二套流执行器

继续 `POST /api/ai/chat/stream`，旧请求不变；新工作台请求为：

```json
{
  "messages": [{"role": "user", "content": "比较本次材料与数据库阳性案例，说明可借鉴关系与证据边界"}],
  "workbench_context": {"workspace_id": "w1", "report_id": "r1"}
}
```

工作台分支以数据库中报告快照的 question、局部请求和材料为准；messages 只是兼容传输，不可覆盖已固定的快照。`workbench_context` 不能携带授权 submission 列表、任意工具输出或科学结论。

进入 SSE 前完成所有权、快照与运行状态检查；对同一报告以 `pending → running` 条件更新防止重复启动。已有工作台报告返回明确冲突或完成状态，前端改为读取结果，不重复触发模型。限流和会话 gate 沿用既有机制，工作台 gate 的 key 由服务器按请求者与 workspace 派生。

事件 envelope 继续使用 `contract_version=2.0` 的 status/tool/content/complete/failed 体系；第一版只展示真实已有的阶段进度，不假造逐材料实时进度。终态仍为 `AnswerResponse`，利用已允许的 metadata 返回：

```json
{
  "artifact_kind": "analysis_report",
  "workspace_id": "w1",
  "report_id": "r1",
  "report_schema_version": "rna-analysis-report/1"
}
```

上例只是 metadata 字段，不是完整 SSE envelope。报告先持久化成功，再发 complete；前端收到 ID 后读取报告。若终态事件丢失，可以凭预先创建的 report_id 恢复已保存结果。错误、澄清和进度是流程状态，不作为第三类科研结果。

状态采用 `pending / running / completed / failed / cancelled / interrupted`。主动停止沿用 AbortController 与后端 cancel_event；后端清理阶段记录取消或失败。运行设置有界 deadline，超时传递取消信号；读取超期且未结束的报告时显示 interrupted，防止服务异常退出后永久显示运行中。本轮不做断点续跑；重试创建新的报告快照，保留旧记录。

## 8. 后端分析接入与文件修改

### 8.1 新增薄工作台服务

| 文件 | 修改 | 职责 |
| --- | --- | --- |
| `backend/api/ai_workbench_routes.py` | 新增 | 工作台和报告元数据 HTTP 接口、参数校验 |
| `backend/backend_operator/ai_workbench_repository.py` | 新增 | 两张表的持久化、owner 条件、revision 更新和报告状态更新 |
| `backend/services/workbench/contracts.py` | 新增 | Material、LocalRequest、InputSnapshot、AnalysisContext、报告与图展示契约 |
| `backend/services/workbench/service.py` | 新增 | 授权绑定、快照创建、报告上下文解析；不编排新的 agent 工作流 |
| `backend/services/workbench/materials.py` | 新增 | 输入规范化、提取展示、已授权 Reader/表格/序列内容读取 |
| `backend/services/workbench/report.py` | 新增 | 已接受证据的报告装配、引用索引、图投影、Markdown 渲染 |
| `scripts/maintenance/init_ai_workbench_schema.py` | 新增 | 单独执行幂等增量建表，不删改既有业务表 |

Python 包按需增加 `__init__.py`。工作台服务不另设消息总线、调度器、租约表或数据仓库。

### 8.2 现有链路的具体接点

| 文件 | 必要变化 |
| --- | --- |
| `backend/app.py` | 注册工作台蓝图；不改变已有前缀 |
| `backend/api/ai_routes.py` | 识别可选 workbench_context；在流开始前解析授权快照；传递服务器 AnalysisContext；复用现有限流、gate、线程和 SSE |
| `backend/api/ai_article_search_routes.py` | 新增授权 PDF source 读取；原上传/状态/取消协议不变 |
| `backend/backend_operator/ai_reader_repository.py` | 增加按已授权 submission 集合读取实体/变体的函数；不能直接暴露无 owner 校验的入口 |
| `backend/services/ai_service.py` | 可选 analysis_context 穿过入口；报告模式强制数据库证据能力，不被普通概念问答分支提前截走；保存结构化报告并返回 metadata |
| `backend/services/v16/workflow.py` | 接收可选 AnalysisContext；将选中材料目录与请求放入需求规划；报告使用独立 SessionState；向执行器传入只读材料访问能力 |
| `backend/services/v16/contracts.py`、`catalog.py`、`tool_specs.py` | 注册材料/比较工具参数与输出、材料来源选择及报告输出契约；已有聊天默认保持原契约 |
| `backend/services/v16/compiler.py`、`executor.py` | 按 Task Requirement 编译新工具调用；执行器分发材料/计算工具，输出不可变 EvidenceItem |
| `backend/services/v16/planner.py` | 告知材料来源与可用分析能力；工具选择随证据变化，不按五个报告章节拆机械任务 |
| `backend/services/v16/evidence_projection.py`、`answer_packet.py`、`evidence_requirement_coverage.py` | 为新工具提供准确的事实投影、需求覆盖与引用信息，避免工具执行了但答案侧看不到 |
| `backend/services/v16/composer.py`、`contracts.py` | 增加报告格式输出；只消费被接受的 answer_packet，保留只读校验 |
| `backend/services/v16/workbench_tools.py` | 新增，集中放材料证据读取、序列比较、表格摘要的 V16 adapter |
| `backend/services/sequence_service.py`、`backend/api/sequence_routes.py` | 将现有序列检索/比对循环下沉为服务函数；API 与 agent 共同调用；保持旧响应兼容 |

现有 `graph_tools.py` 的公开授权范围保持不变。`gate.py` 仅在新工具登记运行能力时必要调整，不增加语义判断。`judge.py` 沿用单一语义审查职责，不能另加“报告审核 agent”来修补前面丢失的条件/来源。

### 8.3 材料如何真正进入 V16

`AnalysisContext` 由服务器构造，分成两部分：规划可见的材料 ID、种类、描述、局部请求和本次范围；仅服务端使用的 owner、授权 submission 集合及材料读取器。后者不出现在模型可填写的工具参数中。

材料目录是分析对象与来源定位，不是已经被接受的实验事实。事实必须通过已校验工具读取，形成 EvidenceItem，再经过现有 Judge、Evidence Use 和 answer_packet 才能支撑报告。

Task Requirement 继续是唯一用户语义契约：保留 field/scope/comparison/source_sets 等语义，增加可选的材料引用范围，明确 `database_public` 与 `selected_materials` 来源域，并保留旧 source_sets 的兼容映射。材料引用只约束内容范围，不能扩大权限。Tool Intent 只提交工具执行参数和证据引用，不再复制一份科研需求；Compiler 仍是唯一执行前校验器。

工作台报告入口使用新的 SessionState，不载入旧 Assistant 的证据 checkpoint；报告 ID 用于分析证据命名，工作台 ID 用于材料查找和并发隔离。这保留跨输入记忆，又防止“同一句问题换了材料，仍复用旧结论”。历史报告可查看，第一版不默认将历史模型结论再作为新报告的实验证据。

### 8.4 第一版新增三个有界工具

| 工具 | 输入与执行 | 不可变输出 |
| --- | --- | --- |
| `material_evidence_query` | 已选材料引用、片段/字段/分页；服务器校验其属于快照。Reader 优先读取持久化实体/事实图，不能重建不存在的 CPR 全文 | 事实、来源定位、材料版本、验证状态、条件及结果；缺失内容明确标识 |
| `sequence_similarity_search` | 已读取的序列证据引用、数据库范围或显式候选证据引用、比对参数；直接调用 sequence_service，不进行本机 HTTP 自调用 | 候选记录、实际算法/参数、比对区间/方向、identity、覆盖率、比对字符串及范围限制 |
| `table_summary` | 已选表格/已读取行证据、确认过的列映射、允许的分组/计数/范围或描述性汇总 | 输入行定位、所用字段/单位、分组与计算值、不能比较的记录及理由 |

现有数据库行查询和公开 `graph_evidence_query` 继续提供阳性案例及其上下文。材料工具可以复用 `PublishedGraphProvider`，但必须使用单独 adapter，并由服务端限定 `authorized_submission_ids`；读取私有材料时 `include_public_records=False`，公开参照仍由公开工具负责。不能把选中 submission IDs 塞入现有 graph scope 绕过原边界。

原 `/blastn` 是 Smith–Waterman 实现，其遗留 evalue 不是经过 BLAST 校准的显著性量；报告工具不把该值用于统计判断，旧 API 暂保兼容。第一版只声明完成了实现中实际执行的方向/范围比较，未做反向互补、全基因组扫描或专门脱靶评估时必须写明。

`table_summary` 不允许任意 Python/SQL 代码，不自动跨不同剂量、时间、终点和单位汇总药效。遇到需要额外工具的分析可以建议该方法，但必须记录为未执行，不能伪造结果。

### 8.5 报告只生成一次事实解释

在现有 ComposerOutput 上增加可选结构化 `report`；报告模式要求该字段，普通聊天不要求。相应 claims 及报告发现均引用同一份已接受证据。来源于材料的新证据不再一律标记为 `type=database`，应区分 `user_material / reader / database / computation`。

报告 assembler 做确定性工作：收集已引用证据、保留来源与条件、构建网络、渲染统一五部分视图。正文、图和下载 Markdown 从同一份结构化报告派生；不再调用第二个模型重写报告，也不让前端从自然语言反推节点和关系。Composer 的输出不被删除、修补或偷偷重写；若引用/结构校验失败，记录失败并展示可理解错误。

引用同时保留两层身份：V16 执行证据 `evidence_id`，及其中具体的行/变体/计算结果 `evidence_unit_id`。新报告维护 `evidence_index`，以稳定 evidence_unit_id 指向这两层来源；普通表格/比对结果也由服务端生成稳定的单元 ID，不能把一个查询返回的所有行当成同一实验。

结构化报告最小外形：

```json
{
  "schema_version": "rna-analysis-report/1",
  "report_id": "r1",
  "overview": {"scope_summary": "本次选中材料及请求", "conclusions": []},
  "positive_references": [],
  "findings": [],
  "implications": [],
  "methods_and_limits": {"executed_methods": [], "suggested_methods": [], "limitations": []},
  "evidence_index": {},
  "network": {"nodes": [], "edges": []}
}
```

创建参考案例时记录正向结果依据与确认状态。每条事实性边必须能定位到 accepted EvidenceItem 的具体单元；假设边也必须关联已接受的前提证据，并清楚标记假设，不能混入实验事实。

## 9. 阳性案例的弹性网络图

### 9.1 图中展示什么

默认围绕当前输入对象展示阳性实验案例；按需展开相连靶标、物种、递送条件与结果。案例节点以实验变体/条件为单位；一篇论文的不同处理不合并成一个无条件的“有效”节点。

关系分三类显示：文献/数据库记录关系、实际计算得到的关系、待验证的条件性假设。节点形状区分输入/案例/生物学对象，边样式区分三类关系；未验证假设默认不展示，可显式开启。保持当前输入的醒目标识和图例。

关系必须有可读标签，例如“来源于”“靶向”“在该条件下观察到”“该区间序列相似”。不新增含义不明的“相关”边，也不以数据库出现频率或 agent 自报 confidence 作为疗效强弱。

物理布局的距离、弹力与节点大小只服务可读性，**不代表生物学相似度、效能或证据可信度**。比对值显示在边详情中，不让画面距离暗示一个未经定义的综合评分。

### 9.2 渲染与组件协议

使用仓库已有 ECharts / vue-echarts，`graph + layout: force + draggable + roam`，不新增可视化依赖。修改已有 `EvidenceNetwork.vue`，保留 `view`、`selectedIds`、`select-evidence(ids)`；新增 `select-node(nodeId)` 和 `select-edge(edgeId)`。

报告到旧组件的适配形状保持：

```json
{
  "workspace": {"current_anchor_refs": [{"object_type": "paper_entry", "object_id": "entry-1"}]},
  "network": {
    "nodes": [
      {"id": "n1", "kind": "input", "label": "当前输入", "is_anchor": true, "evidence_unit_ids": ["u1"]},
      {"id": "n2", "kind": "positive_case", "label": "参照实验", "is_anchor": false, "evidence_unit_ids": ["u2"]}
    ],
    "edges": [
      {"id": "g1", "source": "n1", "target": "n2", "relation": "该区间序列相似", "claim_type": "computed_relation", "evidence_unit_ids": ["u3"]}
    ]
  }
}
```

这里的 `workspace` 只是展示适配字段，不能被用于扩大查询权限。示例 IDs 为契约示意，实际输入锚点必须来自已保存的材料/实体；每个 evidence_unit_id 都需存在于本报告 evidence_index。

节点/边详情包含来源、具体实验条件、结果、计算参数、比对范围及相关发现。图只画本次报告引用范围内的关系，服务端返回节点/边数量与截断信息；初始显示直接相关邻域，剩余内容从已有结果中展开，避免整库图铺满页面。

### 9.3 六条交互规则

1. 拖节点只改变布局；提供固定位置和重置布局。布局以 report_id 保存在本地，不写入科学关系。
2. 点击节点/边，打开 evidence drawer，并高亮引用相同 evidence_unit_id 的报告发现。
3. 点击报告来源标记，高亮图中相应节点/边；未绘制的有效证据仍可直接在侧栏查看。
4. 选择证据与勾选分析材料使用独立状态；不能把 `selectedEvidenceIds` 当成下一次分析输入。
5. “加入下次对照”是显式动作，将可访问的案例引用保存为材料并选中；已有报告和图保持不变，新报告生成后才更新分析内容。
6. 图错误或没有可显示关系时，保留来源列表和报告；键盘可从列表访问全部证据。无效端点或无来源关系在服务器校验时拒绝，客户端有容错提示，不能让一条坏边导致整页不可用。

## 10. 实施顺序与最小验收

按完整数据链推进，避免先完成空壳网络图再等待证据接入。

| 顺序 | 交付 | 连通判断 |
| --- | --- | --- |
| 1 | 冻结本文契约，新增两表及工作台读写，保留旧入口 | 同一请求者保存/重新打开材料与局部请求，submission 归属正确 |
| 2 | 工作台页面接现有 Reader，完成任务 ID 保留、来源打开和输入规范化 | 已完成论文可恢复提取表；序列/表格/文字能保存并再次读取 |
| 3 | 新工具进入 V16；报告快照接已有 SSE，保存结构化结果 | 真实材料与数据库证据进入同一次报告，终态 ID 可重新取回 |
| 4 | 报告与网络图共用证据索引，接拖拽、点击和显式加入对照 | 图→证据→正文、正文→图的双向链路可用 |
| 5 | 核验选择变化、来源不足及中断状态，整理交付记录 | 不混用未选材料，不把中断任务显示为已完成 |

首个可演示闭环优先使用**一篇已经成功提取的真实论文、一条明确来源的序列和可追溯的数据库参照案例**；这样可以核验交叉分析，不必每次重新付费提取 PDF。再用一个小表格核验导入和行级定位。一天内是否全部完成取决于真实 Reader 图证据的可用性及 V16 新工具契约接入，不能以页面可展示或返回一段文本作为科研报告功能完成的依据。

实现后默认只做以下少量人工/脚本连通检查，尽量复用同一个样例工作台：

- **保存链**：导入/绑定材料、挂局部请求、保存、刷新；材料内容与请求归属一致。换一个匿名会话读取该工作台/Reader source 应拒绝。
- **报告链**：选论文和序列，只启用相应请求，创建一次报告并走真实 SSE；确认引用实际 Reader 和数据库证据，complete 后 GET 能恢复。
- **选择链**：在同一工作台取消一个材料、创建另一份输入快照；仅核验快照与传入工具范围，不为此再跑完整模型分析；旧报告保持原样。
- **可视化链**：用该真实报告检查一次拖动、图/正文双向高亮、来源打开、“加入下次对照”。后者只改变下一次范围。
- **表格与异常链**：小表格完成保存/读取/一次摘要；取消或模拟断开一次报告连接，確認界面没有虚假完成状态；不重复批量跑模型。

这些检查只证明数据、授权、执行和展示链路接通，不评价科研建议正确率，也不作为效能预测或脱靶安全性的验证。

本轮文档阶段不新增测试代码、不运行模型任务或数据库迁移、不运行完整测试套件。后续实现如发现具体回归且需要自动测试，仅使用 `tests/test_groups.json` 中直接关联的组，通过 `scripts/testing/test_router.py --group-id <ID>` 执行；新模块没有组时先注册稳定 ID。数据库语义确有变更时再选对应数据库组，不把所有已有组列成默认门槛。

## 11. 本次核验记录

核验日期：2026-09-14；对象：当前 `quasar-main` 工作树。已依据源代码核对页面 → 请求 URL → Flask 蓝图 → 服务 → 数据源/证据 → 响应/展示的连接关系，并区分已有能力与上文新增计划。

| 项目 | 本次结果 | 含义 |
| --- | --- | --- |
| Reader / Assistant 路由和代理前缀 | 源码对应关系已核对 | 两条既有请求链入口明确；不等于已调用成功 |
| Reader 所有权和材料来源 | 源码已核对 | 新工作台可复用 requester 查询；尚无选中材料分析接口 |
| V16 公开图授权 | 源码已核对 | 私有 Reader 证据需要单独受限 adapter，不能用现有 scope 直接接入 |
| 网络图协议和渲染 | 源码已核对 | 已有证据点击协议；力导向、拖拽及工作台挂载尚待实现 |
| `HEAD http://127.0.0.1:8100/` | 连接失败，curl 报错 7；命令封装退出码 1 | 当前配置前端端口未连通 |
| `HEAD http://127.0.0.1:5000/api/stats/home` | 连接失败，curl 报错 7；命令封装退出码 1 | 当前配置后端端口未连通，尚未到达 HTTP 路由处理 |
| 模型调用 / Reader 新提取 / 数据库迁移 | 未执行 | 本次无模型成本和业务数据写入 |
| 自动化测试组 / 数据库测试组 | 均未执行；测试退出码不适用 | 按要求只做文档与连通性核验，无全套测试结论 |

未为核验而启动应用：当前 `backend/app.py` 的直接启动路径会连接数据库并可能启动 Reader worker，这会超出本次文档核验的必要范围。待实际修改完成且服务运行后，执行第 10 节最小连通检查；本次不能声明前后端端到端运行通过。

## 12. 与既有架构文件的关系

本方案执行时仍遵守 `CONTEXT.md` 对 Task Requirement、Compiler、Evidence Use 和 Composer 的职责划分。

`docs/ai_reader_assistant_architecture_detailed.md`、`docs/ai_reader_assistant_architecture_review.md` 和 `docs/ai_reader_research_direction_backup.md` 用于理解已有 Reader 能力及历史收缩决定；本文具体约定统一入口、材料与请求保存、选择性分析、报告契约和网络图的增量改造。历史文档中的研究方向服务、agent 通信/runtime 或旧评测结果，不表示这些能力目前仍在线，也不应被当成本轮必须恢复的模块。

## 13. 三个可并行执行的子规划

三个子规划共享本文的 JSON 契约和证据命名规则，但拥有不重叠的写入范围。开始并行工作前只做一次 30–45 分钟的契约冻结：确认 `Material`、`LocalRequest`、`InputSnapshot`、`AnalysisReport`、`EvidenceIndexEntry`、网络节点/边和报告状态的字段；把下方示例作为 fixture。契约冻结不是第四条开发线，目的是让三个分支可以用 fixture 互相解耦。

并行期间不互相修改同一文件。需要另一个分支的能力时使用 fixture、适配器接口或假实现；合并时按第 13.5 节的顺序接通。每个子规划最多以一个真实工作台样例证明链路，不以批量模型运行作为完成条件。

### 子规划 A：工作台前端与材料生命周期

**目标**：让用户可以保存多种材料、为每份材料挂请求、选择本次范围，并查看两类结果；不在浏览器中产生科研结论。

**文件边界**：

- 新增 `src/pages/Tools/AnalysisWorkbenchPage.vue`、`src/stores/analysisWorkbench.js`、`src/api/workbench.js`、`src/composables/useReaderTask.js`。
- 新增 `src/components/AIWorkbench/MaterialPanel.vue`、`AnalysisReport.vue`、`EvidenceDrawer.vue`。
- 修改 `src/router/routes.js`、`src/layouts/MainLayout.vue`；必要时小幅扩展 `src/composables/useAiChatStream.js` 传递 `workbench_context`。
- 不修改 V16、数据库 schema 或报告生成逻辑；网络图使用 C 提供的 fixture 和稳定事件协议。

**执行顺序**：

1. 先实现工作台状态：`saved`、`selected`、`viewing` 三种状态分离；保存 `completedSubmissionId`，不能用表格展示结果反推服务器事实。
2. 接 `POST/GET/PUT /api/ai/workspaces` 的最小契约；保存后刷新仍能恢复材料、局部请求、选择和 revision。
3. 接 Reader 上传、轮询、source 读取；切换页面不取消任务，显式取消才调用 cancel；沿用 `X-AI-Article-Search-Session`，不混用 Assistant session_id。
4. 接报告创建与报告读取；创建时显示输入快照，SSE 只更新运行状态，终态按 report_id 读取结构化报告。
5. 接 C 的网络图事件：节点/边点击只打开详情；拖动只保存布局；“加入下次对照”才写入下一次 selection。

**交付物**：工作台页面、状态 store、薄 API client、Reader task composable、旧入口兼容；附一个可重复加载的 fixture 工作台。A 不要求真实模型输出，使用 report fixture 即可先完成界面链。

**最小连通验收**：同一匿名会话保存后刷新可恢复；另一会话读取返回 404/拒绝；论文 task 的 submission ID 不丢失；选择变化产生新的 `input_snapshot`；报告 fixture 能在正文、图、详情间双向高亮。只检查一次上传状态轮询和一次取消，不跑批量 PDF。

### 子规划 B：工作台后端持久化、授权与 V16 接入

**目标**：把选择范围变成服务器可信的输入快照，使已有 V16 在权限内读取材料、公开阳性案例和计算结果，并将报告运行状态可靠落库。

**文件边界**：

- 新增 `backend/api/ai_workbench_routes.py`、`backend/backend_operator/ai_workbench_repository.py`、`backend/services/workbench/service.py`、`materials.py`、`scripts/maintenance/init_ai_workbench_schema.py`；`backend/services/workbench/contracts.py` 由 C 先冻结后只读引用。
- 修改 `backend/app.py`、`backend/api/ai_routes.py`、`backend/api/ai_article_search_routes.py`、`backend/backend_operator/ai_reader_repository.py`。
- 修改 `backend/services/ai_service.py`、`v16/workflow.py`、`v16/catalog.py`、`v16/tool_specs.py`、`v16/compiler.py`、`v16/executor.py`、`v16/planner.py`、`v16/evidence_requirement_coverage.py`；报告模式的 `v16/contracts.py`、`v16/composer.py`、`v16/evidence_projection.py`、`v16/answer_packet.py` 由 C 独占。
- 修改 `backend/services/sequence_service.py`、`backend/api/sequence_routes.py`，将序列比对逻辑下沉为可复用函数；保留旧 `/api/blastn` 响应。
- 不修改 A 的 Vue 文件；不修改 C 的报告字段解释和图布局语义，只实现其已冻结的类型与证据接口。

**执行顺序**：

1. 建两张表和 owner/revision 条件，先完成工作台 CRUD、Reader submission 归属检查、报告状态迁移。
2. 创建 `AnalysisContext`：服务器保存的材料目录、局部请求、输入 hash、授权 Reader IDs 与读取器分离；客户端只能提交引用，不能提交证据事实、owner 或文件路径。
3. 在 `ai_routes.py` 的现有 SSE 入口增加可选 `workbench_context`；复用既有限流、会话 gate、cancel_event 和 SSE envelope，不新增第二个 worker/流协议。
4. 注册三个有界工具和冻结逻辑。`material_evidence_query`、`sequence_similarity_search`、`table_summary` 均经 `validate_tool_facts`，并让 `EvidenceItem.facts` 与 provenance 进入与 graph evidence 相同的不可变/可审查路径。
5. 使 V16 从新 `AnalysisContext` 建立独立 SessionState；公开 graph adapter 仍固定公开权限，私有 Reader 证据走 owner-checked adapter。
6. 把 WorkflowResult（包括 `terminal=insufficient`）交给 C 的报告 assembler；报告先保存成功，再发送 complete metadata。

**无 accepted evidence 分支（必须实现）**：当前 `workflow.py` 在没有 accepted answer evidence 时会在 Composer 前返回 `terminal=insufficient`，返回的 `ComposerOutput` 没有 `report`。B 不能把它当普通 AnswerResponse 成功结束。报告模式应将该结果落为 `status=completed`、`report.status=insufficient_evidence` 的合法分析报告：第一部分只写范围和未解决问题，第五部分写执行方法/缺口，第二、三部分仅保留有证据支持的空结果或检索缺口，第四部分为空；`conclusions` 不得伪造。SSE 仍发送 report_id 和 `artifact_kind=analysis_report`，前端据 `report.status` 显示“证据不足”，而不是显示失败或成功结论。真正的工具/权限/系统错误才落为 `failed`。

**交付物**：迁移脚本、CRUD 与 source 接口、报告运行状态机、AnalysisContext 注入、三个工具 adapter、旧聊天兼容路径、一次真实或 fixture 的报告持久化。

**最小连通验收**：同一 session 可创建→读取→更新工作台；不同 session 不能读取 Reader source；报告只能绑定同一 workspace 的 snapshot；一次 SSE 完成后 GET 可恢复；无 accepted evidence 得到 `insufficient_evidence` 报告；取消/超时不显示 completed。数据库迁移和模型调用只各执行一次样例，不跑全库测试。

### 子规划 C：证据索引、报告装配与阳性案例网络图

**目标**：定义唯一的科研结果语义，使报告正文、证据详情和弹性网络图来自同一份已接受证据，不让自然语言或前端布局制造关系。

**文件边界**：

- 新增 `backend/services/workbench/contracts.py`、`report.py`、`evidence_index.py`、`network.py`；若 B 已建立同名目录，只新增其中的独立模块，不改 B 的 repository/route。
- 修改 `backend/services/v16/contracts.py`、`v16/composer.py` 中报告模式的结构化输出适配；修改 `v16/evidence_projection.py` 与 `answer_packet.py` 的来源类型和稳定单元 ID。
- 修改 `src/components/DataAssociation/EvidenceNetwork.vue`、`src/components/DataAssociation/EvidenceValue.vue` 的渲染与事件；不负责工作台页面挂载和选择状态。
- 不修改数据库授权、V16 工具执行或 Reader 所有权；通过 B 提供的 EvidenceItem 和 snapshot 接口工作。

**执行顺序**：

1. 固定 `AnalysisReport` 五段结构及 `claim_type`，建立 `evidence_index`：每个结论、案例、计算关系指向具体 `evidence_id/evidence_unit_id`、来源定位、条件和限制。
2. 固定案例/输入/对象节点和三类关系（reported/computed/hypothesis）的边 schema；校验边端点和证据索引存在，拒绝 dangling edge。
3. 从同一结构化报告确定性生成正文、案例列表、网络图和 evidence drawer 数据；没有 accepted evidence 时生成 B 规定的空报告，不调用第二个模型补写。
4. 在 `EvidenceNetwork.vue` 中以 ECharts force graph 替换静态椭圆，新增 node/edge 选择事件、缩放/拖动/重置；物理距离不得输出成科学分数。
5. 打通报告↔图↔详情的 `selectedEvidenceIds` 高亮，保持“选择分析材料”的 state 独立；“加入下次对照”仅发出显式 UI 事件，由 A 落到 workspace selection。

**证据冻结要求**：新工具产生的 facts 不能只通过普通 dict 传给 Composer。它们必须经过 `validate_tool_facts`、EvidenceItem 的不可变构造、Judge accepted IDs、Evidence Use 和 answer_packet；C 的 assembler 只消费 accepted evidence。报告中每个图边、案例条件和计算关系都保留 `source_kind`（`reader/database/computation/user_material`）及执行参数摘要。

**交付物**：报告 schema/assembler、evidence index、network projection、五段报告 fixture、ECharts 网络图、详情数据适配和双向高亮协议。

**最小连通验收**：给定一个 fixture，报告五段均可渲染；点击一条边能定位来源和条件，点击正文引用能高亮同一边；拖动不改变边/报告；非法端点被拒；无关系时列表仍可用；假设边默认隐藏且不被当成实验结果。

### 13.4 并行分支的接口冻结与合并顺序

并行分支只共享以下稳定 ID，不共享内部实现：`workspace_id`、`report_id`、`material_id`、`request_id`、`evidence_id`、`evidence_unit_id`。A 只发送 material/request 引用和选择；B 只返回状态、SSE 与快照；C 只消费证据并返回结构化 report/network。任何分支不得把自然语言 markdown 当作另一个分支的输入协议。

合并按以下顺序执行：

1. 先合并 C 的 schema fixture（不依赖真实查询），作为 A/B 的契约基线。
2. 再合并 B 的工作台 CRUD、owner 检查和 report metadata；用 fixture 代替 V16 运行确认 HTTP 链路。
3. 再接 B 的 V16 工具与真实 EvidenceItem，并让 C 的 assembler 消费实际 accepted IDs。
4. 最后合并 A 的 SSE、报告页面和网络图挂载，执行一次真实样例的端到端连通检查。

若三个分支都需要调整同一个现有文件，优先由其“责任拥有者”修改：路由/API 归 B，报告/证据契约归 C，页面/状态归 A。其他分支提交接口需求，不直接重写该文件。这样可以避免并行开发结束后出现三份相互矛盾的 report schema。

### 13.5 一天内的时间盒与停止条件

| 时间盒 | A 前端 | B 后端 | C 证据/图 |
| --- | --- | --- | --- |
| 0–45 分钟 | fixture 页面骨架 | 契约/迁移草案 | report/network fixture；三方共同冻结字段 |
| 45–180 分钟 | 材料/请求保存与 Reader 状态 | CRUD、owner、snapshot、状态机 | assembler、evidence index、图数据适配 |
| 180–300 分钟 | 报告/详情页与选择状态 | SSE context、一个真实工具接入 | Composer report 分支、force graph |
| 300–420 分钟 | 结果联动、异常态 | 一次真实报告落库 | 图/正文双向高亮与假设边隐藏 |
| 420–480 分钟 | 修复连通问题 | 修复状态与权限问题 | 修复引用/图端点问题，整理交付记录 |

一天版本的停止条件是：一个论文 submission、一条序列、一个有来源的数据库阳性案例能完成保存→选择→报告→证据→网络图回链。若真实 Reader 事实表、模型容量或数据库不可用，保留 fixture 链并将报告标为未连通/证据不足；不为赶时间恢复研究方向 agent，不把静态页面或模型自由回答算作完成。

三个并行规划最终合并为一个工作台，不形成三个用户入口、三个报告格式或三个长期会话系统。
