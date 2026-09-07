# Contract v4：21个历史错误用例的中断复核报告

## 1. 报告边界

本次原计划复核上一轮21个错误用例。用户中断运行并要求立即依据当前已有结果生成报告，因此本报告只评价中断前已经完整持久化的2题，不把尚未落盘的请求、服务端日志片段或隐藏工具结果计入答案得分。

- 原计划题数：21
- 已完整持久化：2
- 未完成：19
- 已持久化集合：自然语言问题集
- 原始结果：`natural_language/contract_v4_21_reverify_run_20260729.json.jsonl`
- 运行器最终汇总：未生成，原因是运行在完成前被中断
- 代码基准提交：`6b078ebb3f8804dc880f93cfebfacbd166b988ca`
- 工作区状态：存在未提交修改，因此该提交哈希不能单独代表实际运行源码
- PostgreSQL：16.14
- 数据库总记录数：7,477
- 自然语言题集SHA-256：`5FD4D300DB0F3B7EE2E7A9CB64014984D5DA73BEBCDF51DD73A816FF97244202`
- 诊断挑战题集SHA-256：`C93E44F8A74CD73EA058D77CE82053A431EDE17A13DB91567F204CB0AD356065`
- 评分标准SHA-256：`4AC35A6A6A63C80087CC6D00850C99C4F4CC64D636A00C9CECF3D7AF11AAC579`

运行前后端已重启，运行器使用`--no-resume`。因此本次首题不是从上一轮测试输出文件续跑；但测试运行器仍使用固定case session ID，这在未来跨运行而不重启后端时存在会话复用风险。

## 2. 当前结果

| Case | 题型 | 终态 | 真实用户得分 | 判定 |
|---|---|---|---:|---|
| V16-NL-N-010 | 规范化/计数 | correction | 0.00 | 没有回答vATPase记录数，只要求用户改写问题；失败码为`V16_PLANNER_TASK_REVISION_REQUIRED`。 |
| V16-NL-M-001 | 简单多任务 | answer | 0.50 | HIGS解释正确，页面展示20条带效应字段的HIGS记录；但检索没有建立“numeric RNAi effects”条件，却把全部359条HIGS记录称为matching records。 |

汇总：

- 平均真实用户得分：0.2500
- 可用成功率（得分≥0.50）：1/2，50%
- 严格成功率（得分≥0.75）：0/2，0%
- 完全正确率（得分=1）：0/2，0%
- 无用户可用答案的链路失败：1/2，50%
- 平均响应时间：78.08秒

运行器将两题都标记为`ok=true`，但这只表示运行器合同满足其终态断言，不表示答案正确。真实用户准确率仍必须依据最终可见回答和可见数据表评分。

### V16-NL-N-010

问题：`How many records target vATPase genes?`

最终只返回：

> I can rewrite this into a version the current evidence workflow can answer.

错误为：

- stage：planner
- code：`V16_PLANNER_TASK_REVISION_REQUIRED`
- message：`planner changed a stable task without increasing task revision`

用户要求的是可由数据库回答的计数，系统没有给出计数或任何可用事实，因此得0分。上一轮该题为0.25，本次下降到0。

### V16-NL-M-001

问题：`What is HIGS, and which HIGS records report numeric RNAi effects?`

概念子任务正确完成。数据库子任务返回20行可见数据，但实际执行的是没有数值条件的`rows_by_filters`，`total_count=359`是全部HIGS记录数，不是“报告数值RNAi效应的记录数”。最终答案仍写成：

> The database contains 359 matching records. The current page shows 20 records.

按简单多任务规则：

- 概念子任务：1.00
- 数据库子任务：0.25
- 子任务平均值：0.625
- 向下量化到0.25档：整题0.50

该题与上一轮同为0.50；数据表传递有所改善，但“数值条件没有编译进查询”的核心问题仍存在。

## 3. Planner输出为何仍在规划阶段被拦截

结论：Planner prompt已经包含新合同说明，但prompt、Planner输出校验和跨轮任务状态合同没有真正形成一个可由确定性代码闭合的系统。问题不是单纯“忘记改prompt”，而是仍依赖LLM精确维护字段来源和任务版本。

### 3.1 `V16_PLANNER_TASK_REVISION_REQUIRED`

当前prompt明确要求Planner保留已有task ID和revision；如果修改依赖或requirement contract，要把revision恰好加1。Workflow随后对完整Task对象作比较：只要`depends_on`或整个`requirements`不相等，而revision没有增加，就直接中止。

这个设计有三个问题：

1. Planner每轮都要重新输出完整Task，而不是只输出新增意图或明确的Task变更。
2. Planner校验阶段会根据当轮工具意图确定性重建`grounding_requirements`和`validity_checks`。任务合同因此不完全是Planner原始输出，也会随当轮工具选择变化。
3. 只要第二轮对answer requirement、optional enrichment、grounding tool或source clause做了任何重述，完整对象就可能不相等；模型即使保持用户意图，也可能忘记增加revision。

因此，保护规则本身有价值，但它被放在了错误的责任边界上。稳定Task合同应由Workflow保存；Planner在后续轮次应只提交：

- 新的tool intents；
- 未解决requirement ID；
- 或显式、最小化的`task_patch`。

只有显式patch真正改变用户要求时，Workflow才应确定性地产生新revision。不能要求LLM重发完整合同并自行维护版本号。

### 3.2 `planner_missing_semantic_field_scope`

本次已持久化的2题没有保存这一错误，但同一中断运行期间服务日志出现过该错误。由于对应case没有完整落盘，本报告不把它计入逐题指标。

当前prompt已经说明：

- 每个新证据意图要给出`semantic.operation`；
- 单任务中，如果argument intent已填ToolSpec字段槽，可以省略`semantic.field_scope`；
- 语义域请求仍必须给出`semantic.field_scope`。

但同一prompt又说明“requirement owns requested fields”，这与当前Validator的接受条件没有完全闭合。Validator只接受以下三种情况：

1. operation属于预定义fieldless集合；
2. `semantic.field_scope`存在；
3. ToolSpec的语义字段参数已经在`argument_intent`中填满。

如果Planner把字段正确放在answer requirement的`field_concepts`中，却没有重复放进`semantic.field_scope`或工具参数，Validator仍会在Planner阶段拒绝。也就是说，统一requirement已经知道字段，但Planner校验没有从该统一来源确定性派生工具字段。

此外，Planner的一次性重试提示是通用文本，只告诉模型“修复JSON/reference contract”，没有提供：

- 哪个intent缺字段；
- 该工具的语义字段槽名称和基数；
- requirement中已经存在、可以安全派生的字段；
- 应构造的最小合法修复。

因此prompt虽已更新，但错误恢复prompt和Validator的数据来源仍未同步。

## 4. 是否是统一适配层造成

这两个阻断都发生在执行前：

- `planner_missing_semantic_field_scope`发生在`Planner._validate`；
- `V16_PLANNER_TASK_REVISION_REQUIRED`发生在Planner返回后、Workflow合并Task时；
- V4 unified adapter、Executor、Judge和Composer尚未开始处理该轮意图。

所以这两类错误的直接根因不是V4适配层丢字段。它们反映的是Planner边界仍有两套来源：

- requirement中的用户语义；
- semantic intent或argument intent中的执行字段。

以及两套任务所有权：

- Workflow保存的稳定Task；
- Planner每轮重新生成的完整Task。

## 5. 修复方向

不建议放宽这两个gate后直接执行不完整查询。应改为确定性补全和最小差异更新：

1. 后续轮次不再让Planner重发完整Task合同；只传稳定Task的只读摘要，并只接收intent或显式patch。
2. revision由Workflow根据已验证patch自动递增，不由LLM填写。
3. 将requirement的`field_concepts/source_sets/value_kind/match_mode`作为唯一语义来源。
4. Compiler按ToolSpec从requirement确定性投影到工具字段槽；只有存在多种合法投影且无法选择时，才要求Planner提供`semantic.field_scope`。
5. Planner Validator发现缺字段时，先尝试从其绑定的requirement补全；补全存在冲突时才拒绝。
6. 重试反馈必须携带具体intent ID、ToolSpec字段槽、基数、绑定requirement ID和允许的候选字段。
7. 为“首轮grounding、次轮count”的家族查询建立跨轮回归测试，断言Task合同不因工具阶段变化而触发revision错误。
8. 测试运行器每次正式复核使用唯一run session ID，case ID只作结果标识，避免同一后端进程内的历史会话状态污染。

## 6. 当前结论

当前2题不能代表21题整体结果，也不能用于替换上一轮正式21题指标。它们足以证明：

- 新链路仍会把可回答问题阻断在Planner阶段；
- 数据表证据可以传到用户界面，但查询语义仍可能没有进入实际过滤条件；
- prompt已做过同步修改，但仅修改prompt不足以解决问题；
- 需要把字段投影和Task revision从LLM职责移到确定性合同层。
