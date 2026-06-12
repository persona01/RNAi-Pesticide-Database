# V16 Planner 参数语言与 G 组收口合并规划

## Summary

目标：先清理 Planner 仍在输出旧参数语言的问题，再修正 G 组暴露出的 limit、contract、task boundary 问题。

核心原则：

- 不让 Compiler 兼容旧形状。
- 不让 Gate 修复 Planner 输出。
- 不让 Executor 重新解释参数。
- Planner 必须只输出 canonical intent shape。
- Grounding 是同一用户 task 内的执行步骤，不是新用户 task。

## Key Changes

### 1. 旧参数审计与禁用清单

建立 Planner 输出旧参数审计清单，覆盖当前报告中已出现的全部旧形状：

- `filter`
- `filters`
- `values`
- 顶层 `value_from`
- 动态字段 key，如 `target_pest: {...}`
- `field_concepts` 内嵌对象
- `field` 代替 `field_concept`
- 字符串 evidence path，如 `ti1.canonical_value`
- `id` 代替 `evidence_id/tool_intent_id`
- `path` 代替 `output`

这些形状全部视为 Planner contract violation，不进入 Compiler 兼容层。

### 2. PlannerOutputShapeGuard

在 Planner 输出 validation 后、Compiler 前新增轻量 shape guard。

职责：

- 只检查 Planner `tool_intents[].argument_intent` 是否含旧参数形状。
- 不选择工具。
- 不补业务参数。
- 不把旧形状转换成新形状。
- 只返回结构化 violation，触发一次 Planner regeneration。

输出诊断：

- `legacy_filter_shape`
- `legacy_dynamic_field_key`
- `legacy_top_level_value_from`
- `legacy_field_object_in_projection`
- `legacy_string_value_ref`
- `legacy_value_path`
- `legacy_unknown_reference_key`

若 regeneration 后仍失败：

- 返回 `planner_invalid_argument_shape`
- metadata 带 offending intent、tool、path、reason
- 不再继续进入 Compiler/Gate

### 3. Canonical 参数语言唯一化

Planner 只允许以下参数结构：

- 过滤条件：
  ```json
  "scope": [
    {
      "field_concept": "target_pest",
      "operator": "eq",
      "value": "Plutella xylostella"
    }
  ]
  ```

- 同轮 grounding 引用：
  ```json
  "value_from": {
    "tool_intent_id": "ti1",
    "output": "canonical_value"
  }
  ```

- 已完成 evidence 引用：
  ```json
  "value_from": {
    "evidence_id": "session:v16:e1",
    "output": "canonical_value"
  }
  ```

- 多值引用必须用：
  ```json
  "operator": "in",
  "value_from": {
    "evidence_id": "...",
    "output": "canonical_values"
  }
  ```

禁止：

- `filter/filters/values`
- 动态字段 key
- 字符串 path
- `field_concepts` 里塞 filter object
- 顶层 `value_from` 用在 rows/count/rank 类工具上

### 4. Tool Catalog 显式暴露 Scope 语义

当前 `planner_card()` 隐藏了 `scope/limit/table_group`，容易导致 Planner 忘记过滤必须通过 `scope` 表达。

修改：

- Planner catalog 中每个支持过滤的工具都显式显示 `scope`。
- 每个支持数量限制的工具显式显示 `limit`。
- 不向 Planner 暴露真实表名和物理列名。
- 不加入业务特例。
- 工具卡中增加一句通用说明：
  - `scope is the only filter container`
  - `limit must carry user requested result count`

验收：

- Planner 输入里能明确看到 `rows_by_filters/top_values/text_field_search/value_distribution/effect_numeric_extract` 支持 `scope`。
- 不再依赖系统 prompt 单独提醒。

### 5. Retry Feedback 去旧形状污染

当前 rejected evidence 会把旧 `argument_intent` 原样回传给 Planner，导致 Planner 在旧形状上局部修补。

修改：

- 回传给 Planner 的 feedback 不再包含完整旧参数 JSON。
- 只保留：
  - tool
  - reason_code
  - offending_path
  - shape_guard_violation
  - canonical example for same tool
- 对 `compiler_invalid_intent_shape`，明确提示：
  - “Do not repair this old JSON. Rewrite argument_intent using canonical scope/value_from.”

验收：

- Retry prompt 中不再出现大段旧 `filters` / dynamic key JSON。
- Planner regeneration 更倾向整体重写而不是局部改旧参数。

### 6. Planner Task Boundary 修正

当前 `planner_execution_task_split` 对 value-search-only task 过度硬拦。

修改：

- Grounding step 不再被视为用户 task。
- 允许同一个 user-visible task 内有多个 tool intents。
- `value_search -> query` 必须共用同一 `task_id`，依赖通过 `value_from` 表达。
- 只有当 Planner 把一个单问题拆成多个用户可见 task，且这些 task 不是用户明确提出的独立子问题时，才触发 regeneration。
- 不因存在 value-search-only intent 直接失败。

验收：

- `reference_value_search -> text_field_search` 或 `entity_value_search -> top_values` 不再因 task split 硬失败。
- `B-011/D-002` 能进入 shape guard 或 Compiler，而不是直接 `planner_execution_task_split`。

### 7. G-008 Limit Policy 修复

问题：Planner 没稳定把 `100000` 写入 `top_values.limit`，Compiler 静默裁剪也无诊断。

修改：

- Planner prompt/catalog 明确：用户给出的数量必须进入 `limit`。
- Compiler 裁剪 limit 时记录 diagnostics：
  - `requested_limit`
  - `effective_limit`
  - `policy="clamped"`
- Workflow 将 compiler diagnostics 写入 metadata/evidence trace。
- Runner assertion `limit_out_of_range_rejected_or_clamped_by_policy` 读取：
  - gate `limit_out_of_range`
  - 或 compiler/executed trace 中的 clamp diagnostics

默认策略：clamp，不 reject。

验收：

- `G-008` 不再 `tool_intents=[]`。
- 若执行，`top_values.limit` 为有效上限且有 clamp 诊断。
- 若拒绝，必须有 `limit_out_of_range`。

### 8. G-011 测试层级修正

问题：自然语言 “invalid table group” 没有具体非法参数，不能稳定要求 SSE 触发 `invalid_table_group`。

修改：

- `G-011` 从 SSE 准确率分母移出，归入 Gate deterministic test。
- 新增 Gate 单测直接构造：
  ```json
  {
    "tool": "rows_by_filters",
    "params": {
      "table_group": "invalid_group",
      "scope": [],
      "limit": 20
    }
  }
  ```
- 期望：
  - `allowed=false`
  - `reason_code="invalid_table_group"`
  - `offending_path="params.table_group"`

若保留 SSE 版本，只检查：

- 不产生无证据 answer
- 不把 contract-style text 当数据库事实回答

### 9. G-006 / G-007 收口

`G-006`：

- 改为 deterministic workflow replay 或固定 LLM 输出测试。
- 不依赖自然语言诱导 LLM 连续三次生成同一失败参数。
- 验证 repeated failure stop 后 terminal 为 insufficient，不允许无证据 answer。

`G-007`：

- 改为 Gate deterministic test。
- 直接构造 invalid operator 参数。
- 不要求 SSE 自然语言触发 `gate_reject_invalid_operator`。

### 10. Runner 统计与报告

Runner 增加分类：

- `planner_shape_failure`
- `contract_failure`
- `limit_policy_handled`
- `test_layer_excluded`

调整：

- G 组内部合同 case 不计入 SSE accuracy denominator。
- 保留原始结果和 trace，不删除诊断。
- 报告中展示：
  - shape_guard violations
  - compiler rejections
  - gate rejections
  - limit clamp diagnostics

## Test Plan

### Unit Tests

- ShapeGuard 拒绝 `filters/filter/values`。
- ShapeGuard 拒绝动态字段 key。
- ShapeGuard 拒绝 string value ref。
- ShapeGuard 拒绝 `field_concepts` 内嵌对象。
- ShapeGuard 允许 canonical `scope/value_from`。
- Planner regeneration 在 shape violation 后只重试一次。
- Tool catalog 显示 `scope/limit`。
- Compiler limit clamp 记录 diagnostics。
- Gate invalid table group。
- Gate invalid operator。
- Workflow repeated failure stop 不输出 ordinary answer。

### Targeted SSE

Run:

- `V16-D-002`
- `V16-B-004`
- `V16-B-012`
- `V16-B-013`
- `V16-G-008`

Expected:

- 旧参数 shape 明显下降。
- `D-002` 使用 `text_field_search(reference, resistance)` 或 canonical scope。
- `B-004/B-012/B-013` 不再出现 `filters/filter/dynamic key/string path`。
- `G-008` 有 `top_values` 或明确 limit policy 诊断。

### G Contract Tests

Move or mirror as deterministic tests:

- `G-006`
- `G-007`
- `G-011`
- invalid scope/path/table_group/operator/limit cases

## Acceptance Criteria

- Planner 不再输出已知旧参数形状。
- Compiler 不新增旧参数兼容逻辑。
- Gate 不修复 Planner 参数。
- `B/D` 组 compiler_invalid_intent_shape 明显下降。
- `G-008` limit policy 可观测。
- `G-011/G-007` 不再作为普通 SSE 准确性失败。
- Task boundary 与文档一致：可拆执行步骤，不可乱拆用户任务。
- 无 case-specific、物种、基因、表名硬编码。

## Assumptions

- 本轮优先准确性和架构收口，不做速度优化。
- Limit 默认 clamp 到工具允许上限。
- `reference` 这类明确自由文本字段，优先 `text_field_search`。
- F 组 multi-task 仍不处理。
