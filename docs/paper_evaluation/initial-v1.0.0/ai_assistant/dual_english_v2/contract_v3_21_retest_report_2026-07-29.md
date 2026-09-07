# Contract v3整体修复、清理与21题复测报告

## 结论

整体合同改造、死代码清理、确定性测试和21道上一轮失败题的真实LLM复测均已完成。新链路相对上一轮有显著改善，但尚不能视为完全修复：

- 21题平均真实用户得分：**0.4881**，上一轮为0.0476，提升0.4405。
- 可用成功率（得分≥0.50）：**12/21，57.14%**。
- 严格成功率（得分≥0.75）：**8/21，38.10%**。
- 完全正确率（得分=1）：**6/21，28.57%**。
- 自然语言集平均分：**0.6000**；诊断挑战集平均分：**0.3864**。
- 无网络、服务超时或未保存答案等正式技术失败。运行器合同通过19/21，但该数字不作为真实问答准确率。

本轮最明显的改善发生在单字段检索和聚合统计；主要遗留风险集中在实体数值效应、家族规范化的依赖传递，以及跨表证据来源身份。

## 已完成的整体修复

链路已统一为一条可审计的数据路径：

1. Planner生成带requirement ID、来源集合、值类型和匹配模式的任务要求。
2. Compiler产出原子化`ExecutableIntent`，Executor按同一合同执行。
3. 执行结果通过`EvidenceUse`和`FactAtom`组成唯一`AnswerPacket`。
4. Judge与Composer消费同一个答案包，不再维护独立的“答案证据副本”。
5. Composer采用逐claim校验；不再因一个不支持的句子否决全部正确事实。
6. 基因聚合在统计前应用当前entity index的canonical映射；Gene Type聚合先拆分多标签。
7. 文本检索支持不依赖词序的规范化token匹配，并显式区分`returned_count`和`total_count`。

已删除或停止使用的冗余合同和状态通道包括：

- `EvidenceBundle`及旧`accepted_evidence_by_task`路径；
- `PresenceParams`、`PlannerScopeFilter`、`PlannerValueReference`；
- `SessionState.answer_claims/canonical_values/ranked_values/reference_context`；
- 物理`:answer`证据副本；
- `SemanticIntent.common_scope`双筛选通道；
- 旧Task与Session兼容迁移分支；
- 基于语言正则推断证据角色的大段旧逻辑。

清理后，生产代码中未再发现上述旧通道引用。代码编译通过，完整确定性测试结果为：

- **489 passed**
- **43 subtests passed**
- `git diff --check`无内容错误，仅存在仓库原有的LF/CRLF提示。

## 正式复测完整性

正式输出包含自然语言集10题和诊断挑战集11题，共21个唯一case ID。评审读取：

- 最终用户可见Markdown；
- 用户界面会显示的`data_results`表格；
- 当前PostgreSQL的独立只读核验结果；
- Planner、Compiler、Executor、Judge、Composer trace。

自然语言控制进程首次只保存了2题后退出。随后从检查点继续，保留这2题并补齐其余8题；中断进程产生但未持久化的请求不进入评分。诊断集11题一次性完整保存。

平均响应时间为59.21秒，中位数53.71秒；自然语言集均值53.09秒，诊断集均值64.78秒。

## 分集合结果

| 集合 | 题数 | 平均真实用户得分 | 可用≥0.50 | 严格≥0.75 | 完全正确 |
|---|---:|---:|---:|---:|---:|
| 自然语言问题集 | 10 | 0.6000 | 7/10 | 4/10 | 4/10 |
| 链路诊断挑战集 | 11 | 0.3864 | 5/11 | 4/11 | 2/11 |
| 合计 | 21 | 0.4881 | 12/21 | 8/21 | 6/21 |

分题型结果：

| 题型 | 题数 | 平均分 | 严格成功 | 完全正确 |
|---|---:|---:|---:|---:|
| 聚合统计 | 2 | 1.000 | 2 | 2 |
| 单字段检索 | 5 | 0.950 | 5 | 4 |
| 简单多任务 | 2 | 0.500 | 0 | 0 |
| 跨表比较 | 3 | 0.417 | 1 | 0 |
| 规范化 | 2 | 0.250 | 0 | 0 |
| 单实体/效应 | 6 | 0.125 | 0 | 0 |
| 概念解释 | 1 | 0.000 | 0 | 0 |

## 逐题评分

| Case | 分数 | 判定摘要 |
|---|---:|---|
| V16-C-004 | 1.00 | canonical统计前映射生效，Snf7/SNF7合并为73，Top 10与当前工具结果一致。 |
| V16-D-003 | 1.00 | Notes中7条field trial记录及证据表完整可见。 |
| V16-D-007 | 1.00 | 正确报告1154条总数并展示20条Phenotypic Result示例。 |
| V16-D-012 | 1.00 | 正确区分255条总数和20条当前页，剂量文本可见。 |
| V16-E-002 | 0.25 | 返回了相关物种记录，但仍把百分比绑定成Low/Medium/High分类。 |
| V16-NL-E-001 | 0.00 | 错误报告Tuta absoluta无LC50记录；PostgreSQL实际有4条。 |
| V16-NL-E-002 | 0.50 | 有大量相关mortality百分比记录，但将合取条件拆成两个检索，给出1154和3710两个冲突总数。 |
| V16-NL-M-001 | 0.50 | HIGS解释正确；数值效应未绑定到具体HIGS记录。 |
| V16-NL-N-010 | 0.25 | 搜到73个家族候选，但执行前截断为前10个，错误报告51而非完整90。 |
| V16-NL-X-002 | 0.50 | 两组分布数字正确，但SIGS/HIGS来源标签丢失。 |
| V16-A-002 | 0.00 | 未查询数据库，但返回空澄清，没有解释LC50。 |
| V16-DG-M-003 | 0.50 | off-target概念正确；数据库检索字段及OR语义错误，产生假空结果。 |
| V16-DG-N-010 | 0.25 | 与自然集相同，家族候选在依赖投影中被截断。 |
| V16-DG-E-002 | 0.00 | 只有实体绑定证据，没有生成答案证据。 |
| V16-DG-E-003 | 0.00 | 返回空澄清，没有按metric分组vATPase效应。 |
| V16-DG-E-004 | 0.00 | 未执行低置信度raw-record回退，返回无记录上下文的任意解析数字。 |
| V16-DG-F-005 | 1.00 | 正确报告1154总数并明确展示前20条。 |
| V16-DG-F-007 | 0.75 | 总数255正确，但把“说明页或总数”过拆为两个重叠页面。 |
| V16-DG-A-003 | 1.00 | 先筛Plutella，再拆多标签并聚合，结果与PostgreSQL一致。 |
| V16-DG-X-002 | 0.75 | SIGS/HIGS标签和分布正确，但对统一缺失值口径作了不必要的含糊表述。 |
| V16-DG-X-003 | 0.00 | SIGS与MIGS分布来源被对调，比较结论随之反转。 |

## 遗留根因

### P0：家族候选在依赖投影中再次被截断

`gene_value_search`已正确返回73个vATPase候选，其中43个当前数据库值为非零，共覆盖90条记录；但下一步`count_records`仍使用：

```text
value_from_evidence.path = candidates.*.value
value_from_evidence.limit = 10
```

因此只统计前10个值并得到51。说明“搜索结果不再显示截断”的修复没有贯穿到依赖消费合同。这里不能继续放宽Judge gate；应删除家族全量依赖上的通用limit，或为`canonical_family_members`定义不可截断的typed value set。

### P0：跨表证据缺少稳定的来源身份

同样的两份分布出现三种结果：

- V16-NL-X-002：数字保留，但只能称为e3/e4两个未命名集合；
- V16-DG-X-002：模型根据顺序正确恢复SIGS/HIGS；
- V16-DG-X-003：SIGS/MIGS标签被完全对调。

这说明`FactAtom`保留了分布值，却没有把`source_table_group`作为不可分离的事实键。依靠数组顺序或Composer推断会产生非确定性。应将比较原子定义为`{source_set, field, items, missing_rule}`，并在Validator中禁止交换来源后仍通过。

### P1：语义要求没有被编译为可执行约束

- “knockdown percentages”仍被规划为`knockdown_efficiency IN High/Medium/Low`；
- “mortality increase reported as a percentage”被拆成两个独立检索，而不是一个合取要求；
- “group by metric”没有形成分组输出要求；
- “numeric parse fails then return raw records with low confidence”没有形成条件回退合同。

这些不是证据数量不足，也不应通过放宽Gate解决。需要把`value_kind=percentage`、`match_mode=all_conditions`、`group_key=metric`和`fallback=raw_low_confidence`落实到ToolSpec、Compiler和Executor可验证参数。

### P1：语义域在Planner阶段被错误缩窄

- Tuta LC50只搜索Dosage，遗漏Phenotypic Result和Notes中的4条真实记录；
- off-target/specificity只搜索Relative mRNA Level和Phenotypic Result，遗漏Notes与Reference；
- 字符串`off-target OR specificity`被当作普通文本，而非OR条件。

Catalog已有语义source set，但Planner仍可将其缩窄为不完整字段。Compiler应验证Planner字段集合至少覆盖requirement的必需source set，并把OR组编译为结构化alternatives。

### P1：概念no-database路由仍可落入空澄清

“What does LC50 mean … Do not query records.”没有调用数据库，却没有进入概念回答路径。Router只完成了权限边界，未保证概念任务的答案合同。该路径应直接产生concept task，空澄清必须被终态校验拒绝。

### P2：第二轮证据会重复投影

多道文本题在`data_results`中出现两份相同或重叠表格。它不改变本轮核心事实，但说明保留的第一轮证据与第二轮新证据缺少稳定去重键。建议按`tool + normalized params + row identity + page contract`去重，不能按evidence ID去重。

## 是否继续放宽Gate

不建议继续整体放宽Gate。本轮失败主要发生在Gate之前的语义规划、依赖值截断和Gate之后的来源身份传递：

- 对错误字段、错误来源集合和错误家族总数放宽Gate，只会让错误答案更顺畅地输出。
- 对已经正确的单字段结果，当前逐claim校验已能保留总数和数据表，说明“正确证据被整体否决”的问题已明显缓解。
- 后续修复应增加typed contract和确定性不变量，而不是降低证据要求。

## 结果文件

- 自然语言原始运行：`natural_language/contract_v3_21_retest_run_20260728.json`
- 诊断挑战原始运行：`diagnostic_challenge/contract_v3_21_retest_run_20260728.json`
- 逐题结构化评审：`contract_v3_21_retest_real_user_review_20260729.json`

