# V16字段与证据需求合同修复报告

日期：2026-07-28  
范围：Planner、ToolSpec、Catalog、Compiler、Gate、Executor、Projection、Requirement Evaluator、LLM Judge、Composer、Session  
数据库：项目PostgreSQL正式数据源

## 1. 完成结果

### 1.1 字段合同

- `ToolSpec.argument_slots`与`ToolSpec.field_slots`成为工具参数、字段角色、字段基数、默认值和语义字段目标的唯一合同。
- 21个工具已统一迁移；移除了`intent_slots`、`required_params`、`optional_params`、`allowed_field_roles`、`default_params`等并行定义。
- Planner提示继续使用压缩Catalog，但字段合法性检查改用完整`validation_index()`，不再因提示截断而拒绝`rna_sequence`或`offset`。
- Compiler按字段槽通用处理explicit、semantic domain及兼容的明确字段缩小，不再按工具名维护独立字段绑定分支。
- Gate不再独立维护文本字段白名单或重复字段角色合同；保留运行时数据库可执行性、依赖、权限、重复调用和来源检查。
- Planner引用合同固定为`value_from={tool_intent_id|evidence_id, output}`。Planner JSON Schema已移除Executor专用的`value_from_evidence`、`value_origin`和`path`。

### 1.2 需求合同和证据状态

- Task需求拆分为：
  - `answer_requirements`
  - `grounding_requirements`
  - `optional_enrichments`
  - `validity_checks`
- `record_presence`不再是强制gate；表格和预览属于optional enrichment。
- Evidence状态拆分为：
  - `validity`
  - `requirement_coverage`
  - `disposition`
- `count=0`、合法零记录集和合法零字段查询均可作为完整数据库结果。
- 单个子需求完成、整题未完成时，证据保持`preserved_partial`，不会提前升级为整题`accepted`。
- LLM Judge的accepted集合与确定性覆盖结果合并；弱“证据不足”不能删除正确结构证据。
- LLM Judge的scope、field、task或contradiction硬否决会回写为`invalid/rejected`，不会再进入下一轮或Session。
- partial证据可以进入Composer，Composer只能报告已确认部分并必须保留未解决需求。
- Session分别传递accepted与partial检查点，并使用需求合同指纹阻止旧合同证据静默复用。

### 1.3 分页和投影

- `page_out_of_range`继续表示“存在匹配记录，但当前页越界”，不再降级为数据库空结果。
- Planner反馈显式携带`status`、`total_count`、`returned_count`、`offset`、`has_more`和`is_truncated`。
- rows、ranking、distribution、grouped ranking及tuple统一报告：
  - `source_count`
  - `projected_count`
  - `projection_truncated`
  - `page_truncated`
  - `sampled`
- Composer截取前20项时会明确标记投影截断，不再把样本误当完整结果。

### 1.4 LLM Judge

- `V16_JUDGE_COVERAGE_ENABLED`在代码默认值和环境示例中均为`true`。
- 正式默认链路调用LLM Judge。
- 保留显式关闭参数仅用于非LLM单元测试和故障隔离，不是正式默认行为。

## 2. 删除的死代码

- Workflow内旧Planner/Judge/Composer证据投影副本。
- `PlannerOutputShapeGuard`兼容别名和未使用的`canonical_example()`。
- 未使用的`split_question_parts()`。
- 未使用的SQL模板`count_by_value()`和`count_distinct()`。
- ToolSpec未消费的`output_paths`。
- 未使用的`FieldRef`、`TableGroupRef`、`JUDGE_ADAPTER`。
- 未使用的ToolSpec Registry字段绑定辅助方法。
- Catalog未使用的`planner_view()`与`executor_view()`兼容别名。

保留的`required_semantics`和`accepted_evidence_summaries`解析器是旧Session/旧trace的一次性输入迁移器，不参与新运行时决策，因此不作为死代码删除。

## 3. 验证结果

### 3.1 自动测试

- V16聚焦测试：182 passed，6 subtests passed。
- 完整测试集（现位于 `tests/backend`）：416 passed，43 subtests passed。
- Python compileall：通过。
- `git diff --check`：通过；仅显示Windows换行转换提示。

### 3.2 PostgreSQL真实路径

- PostgreSQL版本：16.14（Debian 16.14-1.pgdg13+1）。
- 严格Catalog加载：5张表成功。
- V16 `count_records`真实查询：
  - status：`ok`
  - validity：`valid`
  - 总记录数：7477
  - 表：sigs、higs、migs、vigs、others

## 4. 唯一一次真实LLM核验

用例：`V16-REAL-002`  
问题：`How many database records target Plutella xylostella?`  
耗时：26.67秒  
结果：Planner contract failure，未进入数据库、Judge或Composer。

首次输出暴露了两个合同问题：

1. Task requirement的JSON Schema当时仍暴露Executor引用字段，模型在answer requirement中生成了`value_from_evidence={evidence_id,path}`。
2. `entity_value_search`已在`argument_intent.field_concept`明确声明字段，但旧检查仍强制重复生成`semantic.field_scope`。

本次真实LLM结果未删除、未覆盖，也未重跑。原始结果：

- `v16-smoke-20260728T113152Z.json`
- `v16-smoke-20260728T113152Z-error-report.json`

针对该失败完成的通用修复：

- Planner需求scope改为纯用户答案范围，不允许执行引用。
- Planner common scope使用独立Planner引用类型。
- Planner输出Schema不再含`value_from_evidence`、`value_origin`或`path`。
- 当ToolSpec语义字段槽已由明确参数满足时，不再要求重复`semantic.field_scope`。
- Compiler provenance从统一字段槽记录已声明字段。

未调用LLM的确定性重放验证表明：同一问题的规范Planner结构无shape violation，两个Tool Intent均成功编译；第二个调用被统一转换为内部`value_from_evidence`，指向第一个实体规范化证据。

## 5. 结论

本轮完成了字段合同和需求合同的单一化，并修复了Evaluator→Judge→Evidence state→Composer→Session之间确认的证据阻断。完整自动测试和真实PostgreSQL路径通过。唯一一次真实LLM用例保留为失败样本，其直接暴露的Schema污染和重复字段需求已经修复；依照“一次LLM核验”限制，没有再次调用模型，因此最终LLM在线通过状态仍需在下一次获准运行时确认。
