# AI Assistant 当前架构（与代码一致）

> 本文按当前代码重写。此前的版本声称有"检索层 / transformer 向量召回 / 六层流程"，与实际运行不符：
> 仓库内没有任何 embedding 依赖；所谓向量函数（`stable_hash_vector`）从未被调用，已删除。

## 实际执行链路

```
用户问题
-> 能力判定（确定性，1 次）
-> Planner（1 次 LLM：输出任务与工具意图 JSON）
-> Compiler（确定性：字段/表组/算子校验，把意图编译成 ToolCall）
-> Gate（只保护运行期状态：依赖是否就绪、用户是否禁用数据库）
-> Executor（确定性 SQL；表组内每张表分别执行）
-> Judge（LLM：语义对齐与充分性判定）
-> Composer（LLM：只消费证据包生成回答）
-> 校验（引用/语言，可降级）
```

对应代码：`backend/services/ai_service.py` → `backend/services/ai_assistant/workflow.py`。

## 各层真实职责

- **能力判定**：`_requires_database_evidence` 用正则区分"概念问答"和"数据库查询"。概念问题走单次模型调用，不查库。
- **Planner**：只输出 `tasks` 与 `tool_intents`，不写 SQL。上下文包含字段提及、表组提及、反馈状态与会话摘要；**不包含任何数据值**。
- **Compiler**：把意图编译成可执行参数；字段名、表组、算子、字段角色都在这里校验。它是执行前唯一的语义校验点。
- **Gate**：不再做字段/语义校验，只检查依赖与用户约束。
- **Executor**：只读 SQL，全部由代码生成；一个工具会对表组内每张表分别查询后合并。
- **Judge**：判断证据是否覆盖用户问题，给出"接受/拒绝"。它是语义裁决者，不是安全边界。
- **Composer**：只能使用 `answer_packet` 里的事实，不能自行补充数据。

## 已知的能力边界（当前设计，不是 bug）

- 过滤条件之间只有 AND，没有跨字段 OR / NOT。
- 没有 JOIN；跨表是逐表查询后在内存合并。
- 行查询只能按 `id` 排序，不能按效应数值排序。
- 聚合只有 COUNT，没有 SUM/AVG/HAVING。
- Judge 判定不足时回答会降级为 `insufficient`。当前版本已改为：结构上满足需求、但 Judge 未批准的证据可作为**部分支持**交付，并在 limitations 中标注。

## 索引与数据

- `entity_index_cache.json` / `gene_index_cache.json` / `entity_record_lookup_cache.json`：由 `scripts/maintenance/build_ai_indexes.py` 构建的别名与绑定缓存，**只能手动重建**；超过 30 天仅打日志。
- `search_index`：部署时构建的全库值索引（`pg_trgm`），供站点搜索与建议使用；只在索引为空或显式 `--rebuild` 时重建。
- 数据库：PostgreSQL 16；assistant 只读。

## 配置开关

| 变量 | 默认 | 作用 |
|---|---|---|
| `ASSISTANT_GATES_SOFT` | true | 语义类校验降级为诊断，不再拒绝 |
| `ASSISTANT_DELIVERY_SOFT` | true | Judge 未批准时，结构完整的证据仍作为部分答案交付 |
| `ASSISTANT_CLAIM_SOFT` | true | 答案中不支持的句子被删除，而不是整题失败 |
| `ASSISTANT_LANGUAGE_STRICT` | false | 设为 true 时恢复"非英文即失败"的严格语言检查 |

## 每次请求会记录一行日志

事件名 `assistant_delivery`，字段包括：`terminal / stop_reason / rounds / judge_accepted /
evidence_total / gate_rejected / tool_errors / structural_fallback / composer_dropped /
language_fallback / elapsed_ms / question_lang`。
