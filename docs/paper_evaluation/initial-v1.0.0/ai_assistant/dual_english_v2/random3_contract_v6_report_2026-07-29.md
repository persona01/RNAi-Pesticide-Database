# Contract v6：三题真实LLM链路复测报告

## 运行定义

- 复测对象：上一轮固定随机抽中的同三题，用于直接比较清除前后结果。
- 固定随机种子：`20260729`。
- 用例：`V16-DG-E-002`、`V16-DG-E-004`、`V16-DG-N-010`。
- 执行方式：当前V16生产HTTP/SSE链路，当前PostgreSQL，单worker，每题一次真实LLM运行。
- 模型重试：0。
- 运行后修复：无。
- 原始结果SHA-256：`6B995D32C033E96209AA848E11B0AA2840685854E519C717C9CC5F78C8FCF1B6`。

## 结果

| 用例 | 最终可见结果 | 工具事件 | 真实用户得分 | 判定 |
|---|---|---|---:|---|
| `V16-DG-E-002` | `insufficient`；未返回Plutella xylostella敲低百分比 | 无 | 0.00 | `repeated_failure`、`no_accepted_answer_evidence` |
| `V16-DG-E-004` | `insufficient`；未返回低置信度原始效应记录 | 无 | 0.00 | `repeated_failure`、`no_accepted_answer_evidence` |
| `V16-DG-N-010` | `insufficient`；未返回vATPase家族计数 | `gene_value_search`、`count_by_field_value` | 0.00 | `semantic_replan_exhausted`、`no_accepted_answer_evidence` |

## 汇总

- 平均真实用户得分：`0.000`。
- 可用成功率（得分≥0.50）：`0/3`。
- 严格成功率（得分≥0.75）：`0/3`。
- 完全正确率（得分=1.00）：`0/3`。
- 网络或容量失败：`0/3`。
- 总耗时：约`261.68秒`。
- 平均耗时：约`87.23秒/题`。

运行器报告执行合同满足`3/3`，但这不能解释为回答正确。公共响应顶层
`kind=answer`，实际终态位于`metadata.terminal=insufficient`；运行器的
`_terminal_from_payload()`没有读取后者，因此把三题都识别为`answer`。同时，
这些旧用例允许`answer`和`insufficient`，且没有答案内容断言，所以没有内容的
不足回答仍通过终态检查。真实用户评分依据最终可见答案，三题均未完成用户请求，
故均为0分。

## 与上一轮比较

旧的`requirement ID`阻断和`V16_COMPOSER_UNSUPPORTED_CLAIMS`整题终止已不再出现，说明对应残余合同确实被清除。但三题仍停在没有可用答案证据的终态：

- 前两题没有产生可见工具事件，当前公开响应只保留`repeated_failure`，不足以区分是Planner未生成可编译意图，还是语义重规划未形成可执行查询。
- vATPase题已经形成候选搜索和计数工具事件，但家族搜索产生的是多个
  `canonical_values`，下游`count_by_field_value.value`只接受单个标量。依赖值
  物化后参数失效，没有产生可接受的计数证据，并在一次语义重规划耗尽后返回不足。

当前公共响应没有携带完整Workflow round trace，因此不能在不重新运行LLM的情况下进一步断言具体失败模块。后续诊断应基于服务端持久化的逐轮Planner、Compiler、Executor和Judge trace，而不能把运行器的终态合同通过率当作准确率。
