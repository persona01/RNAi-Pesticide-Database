# 工作台思考流式输出 + 关联网络图门控 规划（2026-10-20）

需求（原话拆解）：

1. DATA EXTRACTION、ANALYSIS REPORT 两个 tab 增加"大模型思考"的流式输出。
2. ASSOCIATION ANALYSIS 增加按钮 + 遮罩窗，点击后才显示网络图。
3. 先读代码，给出规划（本文件）；不含实现。

## 1. 现状（代码事实）

### 1.1 SSE 契约链路

| 环节 | 位置 |
|---|---|
| 事件模型 | `backend/services/contracts/sse.py:37-68`（`StatusEvent` / `ToolStartedEvent` / `ContentDeltaEvent` / `CompleteEvent` / `FailedEvent`，`SseEnvelope` 为五者 Union） |
| 生成前端 schema | `python scripts/contracts/generate_ai_contract_schemas.py` → `src/contracts/generated/sse-envelope.schema.json`，`npm run contracts:check` 校验不漂移 |
| 服务端映射 | `backend/api/ai_routes.py:485-515`（status/tool/content/result → envelope，`sequence` 递增） |
| 前端解析 | `src/contracts/sseParser.js`（AJV 校验 + 严格 sequence）、`src/composables/useAiChatStream.js:108-153`（按 `status` / `tool_started` / `content_delta` / `complete` / `failed` 分发，未知事件被忽略） |

结论：现有事件里**没有任何 reasoning 通道**，`from` 服务端到前端的思考文本必须新增一类事件，且必须同步改 Python 模型 + 重新生成 schema + 前端处理，否则 AJV 会拒帧。

### 1.2 ANALYSIS REPORT 的流

- `backend/services/v16/workflow.py:180-705` 通过 `emit_status` 发阶段事件：`round_started / planning / planning_done / compiling_tools / gating_tools / running_tools / judging / judging_done / deriving_evidence / composing / composing_done`，外加 `ai_routes.py:460-463` 的 `still_running` 心跳。
- `backend/services/v16/llm_gateway.py:86-200` 的模型调用是**非流式**（`post_chat_completions` 一次返回整包），且 `planner` / `judge` 默认 `thinking=disabled`（`V16_*_THINKING`），报告模式的 composer **不带 thinking 字段**（走 provider 默认）。
- 前端只渲染 `stream.progress`（一行状态）与完成后 `store.artifact.report`；`content_delta` 只用于右侧助手，报告 tab 不吃。

结论：报告侧的"思考"目前既没有数据，也没有展示面。

### 1.3 DATA EXTRACTION 的流

- 提取在后台 worker 里跑：`backend/workers/ai_article_search_worker.py:175-264` 用 `update_submission_progress(submission_id, stage, progress)` 写库（如 `parsing 3/12`）。
- 状态接口 `backend/api/ai_article_search_routes.py:66-77` 返回 `status/stage/progress/warning_message/error_message`。
- 前端 `src/composables/useReaderTask.js` 每 2s 轮询，`AnalysisWorkbenchPage.vue:76` 只显示一行 `status + stage`。
- Reader 模型调用 `backend/services/ai_article_search_llm.py:50-108` 也是非流式，`AI_READER_THINKING` 默认 `disabled`。

结论：提取侧连 SSE 都没有，是轮询；要"流式思考"必须先有可轮询的中间态（跨进程，不能只靠内存）。

### 1.4 ASSOCIATION ANALYSIS 的流

- `AnalysisWorkbenchPage.vue:137-145` 只要 `store.artifact?.report` 存在就渲染 `AssociationAnalysis`。
- `AnalysisWorkbenchPage.vue:359-364` 在报告 artifact 变化时**自动** `loadMatchNetwork()`；`398-431` 内部带 120s 超时的 `getMatchNetwork` 请求。
- `src/components/AIWorkbench/AssociationAnalysis.vue:1-24` 直接渲染 `MatchOverviewNetwork` + `NetworkEfficacyAnalysis`，没有门槛。

结论：现在是"报告一出就预取并直出图"，与"点了按钮才显示"相反。

### 1.5 关键前提验证（已实测）

用当前 `.env` 的模型 `deepseek-v4-flash` 发 `stream: true` + `thinking: enabled` 的请求，逐帧统计：

```
delta keys: {'role': 1, 'content': 130, 'reasoning_content': 130}
reasoning chars: 354   content chars: 321
```

即：**provider 确实按 delta 吐 `reasoning_content`**，方案 A（真流式）在协议层可行；前提是把对应阶段的 `thinking` 打开（默认是关的）。

## 2. 目标交互

### 2.1 两个 tab 的"思考"面板

共用组件 `ThinkingPanel.vue`：

- 位置：DATA EXTRACTION 在状态行下、结果表格上；ANALYSIS REPORT 在进度条下、报告上。
- 可折叠，默认展开但只显示最近 N 行；等宽小字、自动滚到底；标题按阶段分组（报告：planner / judge / composer；提取：window 1/12…）。
- 明确标注 **"Model thinking — not verified output"**，与报告正文视觉隔离。
- 生成中显示 `thinking…` 动画；完成/失败后保留全文但折叠；切换材料/报告时清空。

### 2.2 关联分析门控

- 进入该 tab 先看到一张遮罩：标题说明 + 主按钮 `Build network view`（fixture 模式直接显示示例图）。
- 点击后：遮罩变 loading（带"计算中，可能数十秒"提示）→ 成功则遮罩消失、渲染网络图；失败保留遮罩并给出错误 + `Retry`。
- 取消自动预取：`loadMatchNetwork` 只由按钮（以及报告内"Reload"）触发；已加载后切换 tab 不重复请求。

## 3. 方案选型

| 方案 | 做法 | 真实度 | 增量成本 | 工期 |
|---|---|---|---|---|
| A 真流式（推荐） | 打开 thinking + 流式调用，逐 delta 转发 reasoning | 模型原生思考 | 每阶段 token 与时延上升，需按阶段开关 | 3–4 天 |
| B 编排级"伪思考" | 只把 stage/tool 事件渲染成打字机式时间线 | 无模型思考，只是过程叙说 | 0 token | 0.5 天 |
| C 仅报告侧 A + 提取侧 B | 报告真流式；提取先用阶段/进度表现 | 混合 | 中 | 2 天 |

建议：**先做 B 的 UI 骨架（顺带完成关联门控），再按阶段推进 A**。理由：报告与提取的思考供给路径完全不同（SSE vs 轮询），同时开工容易半途；而 B 的组件正是 A 最终复用的容器，不浪费。

## 4. 实施方案 A（真流式）

### 4.1 契约（先改这一层，否则前后端不同步会 422/拒帧）

1. `backend/services/contracts/sse.py`：新增
   ```python
   class ReasoningDeltaPayload(ContractModel):
       stage: str      # planner | judge | composer | reader
       detail: str = ""  # 例如 round=1 / window=3/12
       content: str

   class ReasoningDeltaEvent(ContractModel):
       event: Literal["reasoning_delta"] = "reasoning_delta"
       payload: ReasoningDeltaPayload
   ```
   并入 `SseEnvelope` union。
2. `python scripts/contracts/generate_ai_contract_schemas.py`，提交 `src/contracts/generated/sse-envelope.schema.json` 变更；`npm run contracts:check` 必须通过。
3. `src/composables/useAiChatStream.js`：新增 `case 'reasoning_delta'`，写入 `streamStatus.reasoning`（按 stage 追加，保留最近 ~20k 字符）。
4. 事件是**纯增量**，不改变 `complete/failed` 终态语义；旧前端遇到新事件会因 AJV oneOf 拒帧，因此前后端必须同批发布（部署清单里写明）。

### 4.2 传输层

`backend/services/deepseek_http_client.py` 新增：

```python
def stream_chat_completions(base_url, api_key, payload, timeout, on_delta) -> tuple[str, str]:
    """POST with stream=True; call on_delta(kind, text) per chunk; return (content, finish_reason)."""
```

- 解析 `data:` 行，`delta.reasoning_content` → `on_delta("reasoning", ...)`，`delta.content` → 累积。
- 复用现有连接池与超时；`stream` 模式下 `response.raise_for_status()` 仍在读流前判断。

### 4.3 V16 网关

`backend/services/v16/llm_gateway.py`：

- 新增 `call_streaming(purpose, messages, on_reasoning)`：与 `__call__` 同样的 settings/thinking 拼装、`RESOURCE_BUDGET` 限流、重试（仅连接类与 429/5xx）、`finish_reason == length` 与空正文判定，最后把累积的 content 走现有 JSON 解析与错误码。
- 现有 `__call__` 保留（低风险），报告链路按 purpose 选择 streaming；或用同一入口加 `stream=False` 参数，减少分叉。
- 4xx 仍收敛为 `V16_LLM_PROVIDER_REJECTED`（本文件 149-160 已有）。
- **保持现有红线**：reasoning 只经回调外送，绝不进入 content/JSON/report（`tests/backend/test_v16_llm_gateway_status.py` 已有断言，需补一条"流式下 reasoning 不污染 content"）。

### 4.4 报告侧串联

`workflow.py` 增加 `emit_reasoning(stage, detail, text)`；`ai_service._run_workbench_pipeline` 把回调包成 `yield {"type": "reasoning", "stage": ..., "content": ...}`；`ai_routes.py` 在 `event_type == "reasoning"` 分支内按 200 字符或 50ms 节流后发 `ReasoningDeltaEvent`，`sequence` 照常递增。

节流是必须的：一次 composer 输出可能上百帧，逐帧一个 SSE frame 会放大网络与 Vue 重渲染压力。

### 4.5 提取侧串联（跨进程）

- 新列（幂等迁移，沿用 `init_ai_workbench_schema` 的写法）：
  ```sql
  ALTER TABLE downstream_reference_submissions
    ADD COLUMN IF NOT EXISTS reasoning_tail TEXT,
    ADD COLUMN IF NOT EXISTS reasoning_updated_at TIMESTAMPTZ;
  ```
- worker：`ai_article_search_llm` 增加 `stream=True` 调用与 `on_reasoning` 回调；worker 内累积，每 512 字符或 1s 调一次 `update_submission_reasoning(submission_id, tail)`（只保留末尾 4000 字符），完成/失败时置 NULL。
- `ai_article_search_routes.py` 的 status 响应加 `reasoning_tail`（仅 `processing` 时返回）。
- 前端 `useReaderTask` 轮询已 2s 一次，直接把 `reasoning_tail` 映射到任务对象；`ThinkingPanel` 渲染"当前窗口"的 tail，窗口完成时归档到阶段列表。
- 注意：2s 粒度是"分段流式"而非逐字流；如要逐字，需要给 reader 单独开 SSE（服务端从 DB 轮询转发），属于额外一项（见 §7 待确认 2）。

## 5. 实施方案 B（关联分析门控，独立可先做）

改动集中在两个文件：

1. `src/components/AIWorkbench/AssociationAnalysis.vue`
   - 新增 `revealed`（默认 `false`）、`loading`、`error` 展示；模板改为：
     ```html
     <div class="graph-stage">
       <MatchOverviewNetwork v-if="revealed" ... />
       <div v-else class="graph-mask" role="region" aria-label="Network view locked">
         <q-icon name="account_tree" size="40px" />
         <p>Build the database match network for this report.</p>
         <q-btn color="primary" label="Build network view" :loading="loading" @click="emit('request-network')" />
       </div>
     </div>
     ```
   - `network-error` 时遮罩内显示错误 + Retry；`network` 到手后自动 `revealed = true`。
2. `src/pages/Tools/AnalysisWorkbenchPage.vue`
   - `359-364` 的 watch 不再自动 `loadMatchNetwork()`（改为清空状态）。
   - 新增 `requestMatchNetwork()`：守卫（未完成报告则提示）→ `loadMatchNetwork()`；把 `@request-network` 接到它。
   - fixture 模式：`loadMatchNetwork` 本来本地返回空网络，保持"直接显示"。
3. 样式：遮罩用半透明底色 + 居中卡片，`min-height` 与图一致，避免布局跳动。

验收：进入 ASSOCIATION 不产生 `/match-network` 请求；点击按钮后发出一次；失败可重试；切换报告后回到遮罩态。

## 6. 成本与取舍（必须让用户拍板）

| 阶段 | 现状 thinking | 打开后影响 | 建议默认 |
|---|---|---|---|
| planner | disabled | 每次规划多一次思考，报告复杂度高时 token 明显上升 | 可开（展示价值高） |
| judge | disabled | 每轮证据审查都多一份思考 | 可开 |
| composer（报告模式） | 不带参数=provider 默认 | 已在思考，只是没展示 | 直接展示，无增量成本 |
| reader（提取） | disabled | 按窗口计费，长论文多窗口，增量最大 | 默认关，UI 提供"深度提取（含思考）"开关 |

补充：开启 thinking 不仅多花钱，**可能改变输出内容**（planner/judge 的思考会影响决策），因此必须按部署用环境变量控制，且 A/B 对比一次同一篇论文的报告质量，再决定默认值。

## 7. 风险与防护

| 风险 | 防护 |
|---|---|
| reasoning 被误当结论 | 面板标注 not verified；后端 reasoning 通道独立于 content；补测试断言 |
| SSE 帧放大 | 200 字符/50ms 合并；前端按 RAF 节流渲染 |
| 契约不同步 | `contracts:check` 进 CI；前端 AJV 严格校验；发布清单要求同批发布 |
| 提取写入放大 | 只在 processing 写、1s 节流、完成后清空、上限 4000 字符 |
| 敏感内容落库 | `reasoning_tail` 短生命周期；不写日志、不进诊断包（现有 `log_submission` 路径不接） |
| 长连接取消 | 沿用 `cancel_event`；流式读取每 chunk 检查取消，避免"停不下来" |

## 8. 测试与验收

| 层 | 组 / 命令 | 关注点 |
|---|---|---|
| 网关 | `--group-id v16_llm_gateway` | 流式下空正文/截断/4xx/取消；reasoning 不污染 content |
| 工作台 | `--group-id workbench_core --group-id workbench_stream` | 新事件在 SSE 序列中的顺序与终态 |
| 报告契约 | `--group-id workbench_v16 --group-id workbench_report` | composer prompt 与装配不受影响 |
| 提取 | `--group-id reader_core` | 进度/尾随思考字段、取消清理 |
| 数据库 | `--group-id workbench_postgres` | 新列的幂等迁移（沿用既有 schema 测试写法） |
| 前端 | `npx vitest run` | 解析新事件、ThinkingPanel 折叠与自动滚动、遮罩门控 |
| 契约 | `npm run contracts:check` | schema 与 Python 模型一致 |
| 手工 | 一篇纸 + 文本材料各跑一次 | 思考可见、报告正常、耗时与 token 前后对比 |

## 9. 排期建议

| 阶段 | 内容 | 预估 |
|---|---|---|
| P0 | ThinkingPanel 骨架 + 关联分析门控（方案 B） | 0.5 天 |
| P1 | 契约 + 流式网关 + 报告侧端到端（planner/judge/composer） | 1.5 天 |
| P2 | 提取侧（流式 reader + `reasoning_tail` + 轮询展示） | 1.5–2 天 |
| P3 | 成本开关、文档、回归 | 0.5 天 |

P1 可独立交付（报告 tab 先有真思考），P2 风险最高（跨进程、写库频率），建议单独一轮验证。

## 10. 待确认

1. 是否接受开启 thinking 带来的 token/时延上升？planner/judge 是否默认开，还是只在"深度模式"下开？
2. 提取页要逐字流式（需为 reader 新增 SSE 端点），还是 2s 粒度的分段刷新可接受？
3. 关联图遮罩的按钮文案与是否需要显示"预计节点数/耗时"（当前接口不返回预估，只能给静态提示）。
