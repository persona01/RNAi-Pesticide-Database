# Contract v6：自然语言集三题真实LLM复测报告

## 运行定义

- 题集：`natural_language_50.json`，未包含任何diagnostic challenge用例。
- 抽样：PowerShell `Get-Random -Count 3 -SetSeed 20260729`。
- 用例：`V16-NL-N-006`、`V16-C-008`、`V16-NL-N-007`。
- 执行：当前V16 HTTP/SSE链路、当前PostgreSQL、单worker、每题一次真实LLM调用。
- 模型重试：0；运行后修复：无。
- 原始结果SHA-256：`FAEE82283B34D621D7A8C0D0B65CE2C5FFE47CD511FED50D79170E5D4F42182A`。

## 逐题结果

| Case | 问题 | 最终结果 | 真实用户得分 | 判定 |
|---|---|---|---:|---|
| `V16-NL-N-006` | Which target genes are most common for Plutella xylostella? | 执行`top_values`，但最终答案只剩“The available evidence does not support a factual answer.”，没有任何排名 | 0.00 | 正确检索证据没有形成可见答案 |
| `V16-C-008` | Show example records for Plutella xylostella target genes. | 返回5条正确物种记录和总数183，但可见列只有ID、target pest和source table，没有target gene | 0.50 | 部分可用，遗漏问题中的核心target gene字段 |
| `V16-NL-N-007` | What RNAi effect evidence is available for PxJHE? | 返回`insufficient`，无工具结果和效应证据 | 0.00 | `repeated_failure`、`no_accepted_answer_evidence` |

## 汇总

- 平均真实用户得分：`0.1667`。
- 可用成功率（得分≥0.50）：`1/3 = 33.3%`。
- 严格成功率（得分≥0.75）：`0/3`。
- 完全正确率（得分=1.00）：`0/3`。
- 网络或容量失败：`0/3`。
- 总耗时：约`316.96秒`。
- 平均耗时：约`105.65秒/题`。
- 运行器执行合同：`2/3`；该指标不代表答案准确率。

## 主要观察

1. `V16-NL-N-006`证明数据库排名工具已经得到证据，但Composer/claim
   sanitization之后支持内容被全部删除，只留下无事实回答。
2. `V16-C-008`证明物种筛选、跨五表检索及分页结果可以传到前端，但投影没有
   保留用户明确要求的`target_gene`字段。
3. `V16-NL-N-007`说明自然语言中的基因别名加效应查询仍可在执行前反复失败。
4. `V16-C-008`的运行器合同失败源于旧断言只允许
   `entity_value_search/rows_by_filters`，实际使用同等通用能力的
   `rows_by_entity`；这是测试工具名称约束过窄，不是本题答案不完整的根因。
