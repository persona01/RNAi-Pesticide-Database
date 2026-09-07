# AI Reader V4 后端整合实施报告

**日期：** 2026-07-28  
**状态：** 已完成并部署到本地 Docker 后端  
**唯一标准：** `ai-reader-benchmark-v4-r1`  
**公共契约：** `ai-reader-result-v4`  
**内部契约：** `ai-reader-entry-evidence-v4`  
**Pipeline：** `ai-reader-pipeline-v4`  
**Policy：** `ai-reader-policy-v4`  
**独立 GPT 评审：** 未使用，也不是 V4 验收要求

## 1. 实施结论

AI Reader 已从“模型平面行直接投影”的 V2 运行链路，整合为 V4
条目—证据变体链路。V1–V3/V2 运行时兼容适配器、旧持久化函数、旧实体表、
旧 flat-records 投影器和旧策展审计代码均已从当前运行路径移除。

V4 的条目身份由以下信息确定：

```text
(规范化靶基因集合, 明确报告的 RNA 序列)
```

- 不同双基因组合和三基因组合是不同条目。
- 相同靶基因集合与相同序列的剂量、递送、制剂、时长和实验程序差异，
  形成同一条目下的不同 evidence variant。
- 序列未报告时生成 provisional identity，不根据相同靶基因自动合并。
- 多基因处理中，不同 measured gene 的分子结果形成不同 evidence variant，
  但继续归属于同一个完整靶基因组合条目。
- Pipeline 不在记录之间补字段、拼接结果或传播结果所有者。

## 2. 最终链路

```text
PDF
  → 全文窗口提取
  → eligibility stage（默认 frozen；可回滚到 judge）
  → V4 entry identity
  → V4 evidence variants
  → three-tier gate
  → database projections
  → ai-reader-result-v4
  → V4 repository
  → V4-only API and frontend adapter
```

Eligibility stage 当前默认设为 `frozen`：不发起远程 judge 请求，窗口候选按原顺序
进入 V4 contract，并以 `published_without_judge_count` 单独记录；这些候选不会被
伪记为 accepted 或 uncertain。设置 `AI_READER_ELIGIBILITY_MODE=judge` 可恢复原
source-grounded judge。judge 模式下，缺失或未验证引用的 ineligible 判断仍会降级为
`uncertain`，进入复核路径，不直接删除。

## 3. 三级 Gate

| 等级 | 使用范围 | 执行动作 |
|---|---|---|
| hard | 可确定的结构或科学矛盾 | 优先阻断矛盾字段；身份缺失时隔离 candidate |
| soft | 所有者、序列、引用、枚举或图表值存在语义不确定性 | 保留条目/variant，标记 `needs_review` |
| allow | 相容冗余、可选字段缺失、同条目不同实验方案 | 正常投影并保留诊断 |

### 3.1 Hard Gate

- 必要 entry identity 缺少 Target Gene。
- 明确、已在原窗口中验证的 owner quote 证明结果属于另一个排他靶基因集合。
- 明确相对表达量与“下降百分比”存在算术矛盾。
- 非法字段类型、注册表缺失或同一字段的逻辑值与物理别名值冲突。
- repository 引用了不存在的 entry、evidence variant，或 entry/variant
  所有权发生冲突。

Hard Gate 优先只删除矛盾结果字段。例如 owner 错配不会删除剂量、递送或条目
身份。无法建立条目身份的 candidate 会进入独立 quarantine 表，不会从审计链
中消失。

### 3.2 Soft Gate

- RNA 序列未报告或无法确定。
- owner_binding 缺失或格式不完整。
- owner quote 缺失或无法在来源窗口验证。
- owner 声明与条目不一致，但缺乏已验证的正面来源证据。
- 原文值有意义，但不属于冻结枚举。
- 发育阶段表达无法可靠转换为结构化枚举。

软 Gate 不阻断公共记录中其他受支持字段。未投影原值保存在
`unprojected_fields_json`，对应决策保存在 `gate_decisions_json`。

### 3.3 Allow/diagnostic

- `Duration` 已经为结果提供时间限定，不要求完整时间链。
- 同条目下不同剂量、制剂、递送或处理时长。
- 分号、加号、逗号或 `and` 仅作为多基因集合分隔符。
- Gene Type 等当前主动暂停字段。
- 缺少非核心或可选字段。

## 4. 多基因结果拆分

Prompt 和契约共同执行以下规则：

1. `target_gene` 和 `owner_binding.target_genes` 都必须表示完整处理组合。
2. 如果三基因处理分别报告 GeneA、GeneB、GeneC 的 mRNA 结果，应生成三个
   evidence variant。
3. 三个 variant 的 entry identity 相同。
4. 每个 variant 的 `measured_genes` 只包含该结果实际测量的基因。
5. 即使两个 measured gene 的数值相同，也不得去重为一个 variant。
6. 单基因结果不得因名称重合传播到双基因或三基因条目。

## 5. 数据库实施

执行迁移：

```text
backend/scripts/migrations/ai_reader_v4.sql
```

迁移前创建了可恢复数据库快照：

```text
schema: ai_reader_pre_v4_backup_20260728
submission rows: 3
record rows: 15
log rows: 9
```

迁移后的实际状态：

```text
旧结果记录清空并标记需重新处理: 3
旧实体表剩余数: 0
V4实体表数: 4
备份submission数: 3
```

三个历史 submission 当前状态为：

```text
failed / unsupported_ai_reader_schema_removed
```

这是有意行为：旧结果无法在条目身份语义改变后安全地自动转换成 V4，必须重新
处理。原数据仍可从备份 schema 恢复。

V4 表：

- `downstream_reference_entries`
- `downstream_reference_evidence_variants`
- `downstream_reference_quarantined_candidates`
- `downstream_reference_projections`

已删除旧表：

- `downstream_reference_records`
- `downstream_reference_observations`
- `downstream_reference_treatment_arms`
- `downstream_reference_curation_groups`

## 6. API 与前端

- API 只读取 `ai-reader-result-v4`。
- 删除了旧结果自动转换为 V2 的读取适配器。
- 非 V4 stored result 会被明确拒绝，不会静默改写。
- 前端 adapter 只接受 V4。
- 行级保留 `entry_id`、`evidence_variant_id`、`validation_status` 和
  `review_flags`。
- 内部 owner quote、来源页、未投影字段和 Gate 细节不会泄漏到公共结果。

## 7. 删除的死代码

已删除：

- `backend/services/ai_reader_pipeline/flat_records.py`
- V2 processor/routes/worker 测试文件
- `backend/scripts/migrations/ai_reader_v2.sql`
- 旧 observations/arms/curation-groups repository 路径
- V1/V2 public result adapter
- 旧 evidence-graph 策展 evaluator 和 Gold 导出代码
- 对应旧策展脚本、测试和 schema 文档
- 过时的 `ROLLBACK_TO_SINGLE_PASS.md`
- `policy.py` 中未被引用的 V3 schema/policy 常量和旧 arm/role 规则

保留：

- 当前 V4 benchmark registry。
- 已冻结 V4 benchmark prediction、Gold、judgment 和 hash manifest。
- V4 系统内部的通用 `*-v1` 子格式，例如 benchmark run manifest 和窗口格式。
  这些不是已删除的 AI Reader V1 标准。

冻结历史 prediction 中可能记录旧 runtime schema。它们没有被改写，因为修改
冻结文件会破坏 prediction hash。Evaluator 现在将 runtime 文件 hash 作为历史
provenance，而继续严格核验论文、Gold、标准、policy 和冻结 prediction。

## 8. 验证结果

### 8.1 后端

```text
AI Reader / AI Article Search:
146 passed
37 subtests passed
```

其中新增冻结模式与 worker 诊断摘要测试，分别确认远程 judge 不被调用、候选顺序
保持不变、judge 回滚路径仍可用，以及 `published_without_judge_count` 不在任务持久化
时丢失。

关键架构、processor、repository、routes、worker 复核：

```text
15 passed
16 subtests passed
```

Python 编译检查通过。

### 8.2 前端

隔离 Vitest：

```text
1 test file passed
3 tests passed
```

主工作区由于没有可调用的 Vitest binary，另外执行了原生 Node V4 adapter
smoke test，确认：

- V4 元数据能够进入展示模型；
- V2 会被拒绝。

### 8.3 部署

- Docker 后端镜像重建成功。
- `rnai-backend` 容器重新创建并启动。
- PostgreSQL 连接成功。
- AI Article Search worker 正常启动。
- `/api/AI_article_search/tasks/1` 返回预期的 session 校验响应。
- 容器启动后旧实体表没有被重新创建。
- evidence variant 的 `owner_binding_json`、`unprojected_fields_json`、
  `gate_decisions_json` 三个审计列均存在。

## 9. 尚需重新产生的数据

本次实施完成了代码、数据库和本地容器部署，但没有重新调用 DeepSeek 对历史
三篇 submission 或 benchmark 论文进行模型提取。原因是旧预测不能伪装为 V4
原生结果。

后续若需要新的效果分数，应：

1. 使用当前 V4 pipeline 重新运行论文；
2. 冻结新的 `ai-reader-result-v4` prediction；
3. 用现行 V4 deterministic evaluator 评估；
4. 将新结果作为新的 run/revision，而不是覆盖历史 hash。

当前自动化测试证明契约和错误传播边界已经实现；它不等同于新的多论文泛化
精度结论。
