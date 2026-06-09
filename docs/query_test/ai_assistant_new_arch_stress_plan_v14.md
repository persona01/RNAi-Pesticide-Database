# AI Assistant 新架构压力用例 v14

## 目标

仅考察当前新链路：

`SSE API -> QuerySurface -> SemanticFrame/CapabilityRouter -> HybridRetriever -> TrustedSlotBinder -> AnalyticIntent -> PlanGenerationPipeline -> PlanPosthocGuard -> ToolRegistry -> PlanGraphExecutor/ToolExecutor -> ResultNormalizer/ResponseSynthesizer -> SSE/UI Adapter`

不考察旧链路。以下名称只能出现在禁止断言，不得作为期望执行路径：

- `sql_query`
- `answer`
- `clarify`
- `open_table`
- `query_database`
- `navigate`
- `legacy_plan_builder`
- `legacy_decomposer`
- `legacy_scheduler`

## 用例规模

共 128 条，8 组，每组 16 条。

| 组 | 数量 | 重点 |
| --- | ---: | --- |
| A capability_route | 16 | 顶层能力路由、概念/帮助/导航/数据/澄清边界 |
| B retrieval_binding | 16 | 索引召回、别名、枚举、假阳性、trusted slots 传递 |
| C semantic_plan | 16 | Semantic IR、单任务计划、工具选择、计划后置校验 |
| D tool_contract | 16 | 8 个新工具、必填输入、参数化 SQL、未知工具拒绝 |
| E plan_graph | 16 | 多任务拆解、并发、6 类依赖、失败传播、结果合并 |
| F fault_recovery | 16 | 重生成、拒绝、编译/DB/LLM/SSE 故障及可诊断降级 |
| G sse_frontend | 16 | SSE 分帧、事件顺序、终止状态、前端适配、会话状态 |
| H performance_generalization | 16 | 同义改写、噪声输入、长上下文、并发、稳定性、缓存 |

## 文件

- 用例：`docs/query_test/ai_assistant_new_arch_stress_cases_v14.json`
- 生成器：`backend/scripts/generate_ai_assistant_new_arch_stress_v14.py`

重新生成：

```powershell
python backend\scripts\generate_ai_assistant_new_arch_stress_v14.py
```

## 执行层级

1. `component`：ToolRegistry、Guard、Executor 等组件直接注入，不调用旧兼容层。
2. `fault_harness`：替换单个新链路依赖，验证错误边界、重试上限、状态可观测性。
3. `http_sse`：仅调用 `/api/ai/chat/stream`，采集完整 SSE 事件与最终响应。
4. `full_pipeline`：并发/多轮负载，按 `session_id` 隔离，统计各阶段 timings。

## 统一通过条件

- `expected.tools` 全部属于 `ToolRegistry` 当前 8 个正式名称。
- 数据请求必须经过 plan 校验后执行；不得直接执行 LLM SQL。
- trusted table/filter 从绑定到 validated plan 不丢失。
- 多任务依赖图合法；独立任务可并发；依赖失败不得继续执行下游。
- 回答只能引用真实执行结果；空结果、部分失败必须明确。
- SSE 不挂死；正常请求恰有一个最终 `result`；服务端总是发送 `[DONE]`。
- 响应包含 route、plan、validation、execution、timings 等可诊断元数据。
- 任一旧工具或旧 builder/scheduler 被实际调用，整条用例失败。

## 性能统计

- 预热与冷启动分开。
- 报告 P50/P95/P99、首事件延迟、总延迟、阶段 timings、错误率、挂起率。
- 并发组同时报告吞吐量、连接池等待、DB 查询时间、LLM 时间。
- 性能失败不得和业务准确率混算；两类结果都必须保留。

## 建议报告维度

- 按 `group`、`target_seams`、`expected.tools`、`tags` 聚合。
- 首个失败连接点优先于最终错误文本。
- 单列：旧链路命中、filter loss、未校验执行、依赖越权、结果幻觉、SSE 无终止。
