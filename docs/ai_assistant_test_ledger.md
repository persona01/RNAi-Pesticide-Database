# AI Assistant 可信测试与结果总账（Test Ledger）

- 生成日期：2026-10-24
- 命名说明：下表与历史文件中的 `v16` 即当前 AI Assistant 证据链路（模块已于 2026-10-24 从 ackend/services/v16/ 重命名为 ackend/services/ai_assistant/）。历史运行记录里的 `systems.v16` / `evidence_v16` 字段保持不变，以维持新旧结果可比。
- 范围：仓库内全部 AI Assistant 评测资产（题集、runner、指标器、运行结果、确定性测试）
- 性质：只读盘点 + 合并。**本文件不修改任何历史结果**，只做归并、定级与口径校正。
- 机器可读索引：`docs/ai_assistant_test_ledger.json`

---

## 0. 一句话结论

仓库里**只有一份结果同时满足"冻结快照 + 人工评分 + 双系统对照"**（`initial-v1.0.0`，2026-07-16）；其余 20+ 次运行分属三类，混在一起引用是过去所有指标互相矛盾的根源：

1. **用户可读性结果**（可对外）：`initial-v1.0.0` 50 题、`dual_english_v2` 的 `natural_language` 50 题。
2. **诊断结果**（只对内，不得称准确率）：`diagnostic_challenge` 50 题、各类 smoke / mixed_multitask / 单例。
3. **执行合同结果**（只证明"没崩"）：所有 `contract pass`、runner `ok`、`correction` 终态。

一条纪律：**任何"提升 X%"的结论，必须同时给出"题集名 + n + 四个用户分 + 是否冻结 + 是否子集"**，缺一项即不可引用。

---

## 1. 口径纪律（先读，否则下面的数字都会被误用）

### 1.1 四个用户分（唯一允许混用的定义）

| 指标 | 定义 | 说明 |
|---|---|---|
| `mean` | 全部题 score 的算术平均 | 0/0.25/0.5/0.75/1 五档 |
| `usable` | score ≥ **0.50** 的比例 | "能用"，允许缺项 |
| `strict` | score ≥ **0.75** 的比例 | "严格可用" |
| `exact` | score = **1.00** 的比例 | "完全正确" |

评分档位与阈值见 `dual_english_v2/*/real_user_review.json` 的 `review_basis`（[参考](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/contract_v3_21_retest_real_user_review_20260729.json#L4-L13)）。

### 1.2 陷阱：两代题集对 "usable" 的定义不同

| 来源 | 该文件里的 usable 阈值 | 后果 |
|---|---|---|
| `initial-v1.0.0/assistant_user_accuracy_metrics.json` | `success_threshold: 0.75`（[L11](paper_evaluation/initial-v1.0.0/ai_assistant/assistant_user_accuracy_metrics.json#L11-L20)） | 它报的 "user_success_rate 46%" 其实是 **strict(≥0.75)**，不是 usable |
| `dual_english_v2/*/metrics.json` | `usable_threshold 0.5` / `strict 0.75` | 两套数不可直接相减 |

**本总账的处理**：对 `initial-v1.0.0` 一律用其 `score_distribution` **重算** usable(≥0.5)，并在表中标注 `recomputed`。

### 1.3 六条禁令

1. `contract pass` ≠ accuracy。`v16_official_run_final.json` 的 27/50=54% 是执行合同通过率（[L9-L11](paper_evaluation/initial-v1.0.0/ai_assistant/v16_official_run_final.json#L9-L11)），不得称为准确率。
2. `correction` 不是合法终态（runner 已列为 `OBSOLETE_TERMINALS`，[runner:35-36](tools/evaluation/assistant/run_ai_assistant_evidence.py#L35-L36)）；历史结果里的 correction 只能当归档标签。
3. **39 题是失败子集**：`selection_rule = "All cases previously marked failed"`（[manifest:3](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/scheme_b_previous_failures_retest_manifest.json#L3)）→ 只能当**回归护栏**，含均值回归，不能当能力指标。
4. `diagnostic_challenge` 的 `report_label` 明确是 "diagnostic challenge performance"，不得命名为真实用户准确率。
5. 文件名不等于内容：`contract_v4_21_reverify_run_20260729.json` 名为 21、实际 `total: 2`（[L5](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/natural_language/contract_v4_21_reverify_run_20260729.json#L5)）。入账必须以内容里的 `total` 为准。
6. 单例运行（n=1）只能作故障线索，不能作趋势点。

### 1.4 可信度分级

| 等级 | 判据 | 可否对外引用 |
|---|---|---|
| **A** | 代码+数据库+题集三方固定（freeze manifest / sha256）+ 人工评分 + 双系统对照 | 可以 |
| **B** | 有人工评分与明确口径，但快照未冻结，或样本是子集/非随机 | 可以，须带 caveat |
| **C** | 只有执行合同（terminal/tool/route），无人工评分 | 不可以（只能证明"没崩"） |
| **D** | 单例、命名与内容不符、技术性试跑 | 不可以（仅线索） |

---

## 2. 题集与基准（资产盘点）

### 2.1 用户可读性题集

| ID | 路径 | n | 语言 | 用途 | 状态 |
|---|---|---|---|---|---|
| `benchmark_50` | [benchmark_50.json](paper_evaluation/initial-v1.0.0/ai_assistant/benchmark_50.json) | 50 | en | 第一代用户题集；8 配额（concept 5 / simple_multitask 5 / normalization 10 / single_entity 8 / single_field 7 / aggregate 5 / cross_table 5 / out_of_scope 5） | 冻结于 initial-v1.0.0 |
| `nl_50_v2` | [natural_language_50.json](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/natural_language_50.json) | 50 | en | 第二代用户题集（同配额设计）；**并钉住 entity/gene 索引 sha256**（[L14-L23](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/natural_language_50.json#L14-L23)） | 当前主基准 |
| `dc_50_v2` | [diagnostic_challenge_50.json](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/diagnostic_challenge_50.json) | 50 | en | 链路诊断挑战集 | 仅诊断 |
| `sealed_100` | [formal_questions_100.json](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/readonly_control_v1/formal_questions_100.json) | 100 | en | 密封正式题（纯问题字符串 + sealed mapping） | **从未运行** |
| `sealed_15` | [holdout_questions_15.json](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/readonly_control_v1/holdout_questions_15.json) | 15 | en | 密封留出题 | **从未运行** |

### 2.2 工程题集（CI / 回归）

| ID | 路径 | 用途 | 状态 |
|---|---|---|---|
| `evidence_v1` | [ai_assistant_v16_evidence_cases_v1.json](docs/query_test/ai_assistant_v16_evidence_cases_v1.json) | runner 默认题集，合同回归 | 活跃 |
| `human_v16_5` | [ai_assistant_v16_5_human_cases_v1.json](docs/query_test/ai_assistant_v16_5_human_cases_v1.json) | 人类风格 + 工具调度组 F | 活跃 |
| `smoke_v16` | [ai_assistant_evidence_smoke_cases_v16.json](docs/query_test/ai_assistant_evidence_smoke_cases_v16.json) | 冒烟子集 | 活跃 |
| `mixed_multitask` | [ai_assistant_mixed_multitask_cases_v1.json](docs/query_test/ai_assistant_mixed_multitask_cases_v1.json) | 多任务混合 | 诊断 |
| `router_v16_6` | [ai_assistant_v16_6_router_cases_v1.json](docs/query_test/ai_assistant_v16_6_router_cases_v1.json) | 旧 Router 诊断 | **已归档**，运行时已无 Router |

### 2.3 Runner 与指标器

| 组件 | 路径 | 入口/职责 |
|---|---|---|
| V16 evidence runner | [run_ai_assistant_evidence.py](tools/evaluation/assistant/run_ai_assistant_evidence.py) | `--entry dry_run|http_sse`；`TERMINALS={answer,insufficient,clarification,error}`；输出 JSONL checkpoint + 阶段耗时 |
| no-tool 基线 | [run_no_tool_baseline.py](tools/paper_evaluation/run_no_tool_baseline.py) | 对照组（裸模型） |
| 双基准构建/汇总 | [build_dual_assistant_benchmarks.py](tools/paper_evaluation/build_dual_assistant_benchmarks.py)、[assemble_dual_assistant_results.py](tools/paper_evaluation/assemble_dual_assistant_results.py) | 生成 50+50 与合并结果 |
| 指标计算 | [real_user_accuracy_metrics.py](tools/paper_evaluation/real_user_accuracy_metrics.py)、[dual_assistant_metrics.py](tools/paper_evaluation/dual_assistant_metrics.py) | 由人工评分文件计算四指标 |
| 冻结 | [freeze_and_export.py](tools/paper_evaluation/freeze_and_export.py) | 生成 freeze_manifest（代码/数据库/顺序） |

### 2.4 确定性测试（非 LLM）

- 分组定义：[tests/test_groups.json](tests/test_groups.json)（206 行，含 `v16_stage_latency`、`v16_llm_gateway`、`api_guards` 等）
- 执行入口：`python scripts/testing/test_router.py --group-id <ID>`
- 最近一次全量记录：`489 tests passed; 43 subtests passed`（[21-retest L27](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/contract_v3_21_retest_real_user_review_20260729.json#L27)）

---

## 3. 运行与结果（按时间倒序，含定级）

### 3.1 可对外引用

| 日期 | 运行 | 题集 | n | 系统 | mean | usable(≥.5) | strict(≥.75) | exact(=1) | 合同 | 级 | 关键 caveat | 来源 |
|---|---|---|---:|---|---:|---:|---:|---:|---|---|---|---|
| 2026-07-29 | 21 题定向复测 | 10 NL + 11 DC（非随机） | 21 | v16 | 0.4881（此前 0.0476） | 12/21 = 57% | 8/21 = 38% | 6/21 = 29% | 19/21 | **B** | 非随机样本；明确声明 `runner_contract_is_not_answer_score`；墙钟均值 59.21s | [review](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/contract_v3_21_retest_real_user_review_20260729.json) |
| 2026-07-28 | 39 题失败集复测 | 13 NL + 26 DC | 39 | v16 | 0.429 | 18/39 = 46.2% | 15/39 = 38.5% | 12/39 = 30.8% | — | **B** | 失败子集，仅护栏；均值 43.27s/题 | [report](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/scheme_b_previous_failures_retest_report_2026-07-28.md) |
| 2026-07-16 | 双系统人工评分 | `benchmark_50` | 50 | v16 | **0.53** | **34/50 = 68%**（重算） | **23/50 = 46%** | **13/50 = 26%** | 27/50 | **A−** | 冻结清单存在，但 `working_tree_dirty=true`、283 个未提交文件 → 重建不严格 | [metrics](paper_evaluation/initial-v1.0.0/ai_assistant/assistant_user_accuracy_metrics.json) · [freeze](paper_evaluation/initial-v1.0.0/freeze_manifest.json) |
| 2026-07-16 | 同上（对照） | `benchmark_50` | 50 | no_tool | 0.215 | 13/50 = 26%（重算） | 6/50 = 12% | 3/50 = 6% | — | **A−** | 同上 | 同上 |

### 3.2 第二代题集（合并运行，仅内部）

| 题集 | n | 系统 | mean | usable | strict | exact | 级 | caveat |
|---|---:|---|---:|---:|---:|---:|---|---|
| `nl_50_v2` | 50 | v16 | 0.71 | 41/50 = 82% | 34/50 = 68% | 25/50 = 50% | **B+** | 该代 100 题中 **31 题复用早期结果、69 题新跑**（[manifest](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/incremental_run_manifest.json#L3-L4)，未按套拆分）；代码/数据未冻结 |
| `nl_50_v2` | 50 | no_tool | 0.245 | 14/50 = 28% | 8/50 = 16% | 7/50 = 14% | **B+** | 同上 |
| `dc_50_v2` | 50 | v16 | 0.445 | 26/50 = 52% | 19/50 = 38% | 15/50 = 30% | **B** | **诊断集，不得称准确率** |
| `dc_50_v2` | 50 | no_tool | 0.225 | 13/50 = 26% | 8/50 = 16% | 5/50 = 10% | **B** | 同上 |

来源：[NL metrics](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/natural_language/metrics.json) · [DC metrics](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/diagnostic_challenge/metrics.json) · 人工评分：[NL review](paper_evaluation/initial-v1.0.0/ai_assistant/dual_english_v2/natural_language/real_user_review.json)

### 3.3 只证明"没崩"（C/D 级，不得作准确率）

| 日期 | 运行 | n | 结果 | 级 | 说明 |
|---|---|---:|---|---|---|
| 2026-07-29 | `random3_contract_v5` | 3 | **0/3 通过**（contract_failure 2、composer_policy_failure 1） | **D** | 最新一次运行，样本极小但为当前状态信号 |
| 2026-07-29 | `contract_v4_21_reverify` | **2** | 2/2 通过 | **D** | 文件名写 21，内容 `total:2` |
| 2026-07-28 | `scheme_b_full_fix_single_llm`（V16-E-017） | 1 | 通过，30.31s | **D** | 单例 |
| 2026-07-28 | `scheme_b_single_llm`（V16-SB-001） | 1 | 未通过（correction，126.23s） | **D** | 单例；178 条正确证据未交付 |
| 2026-06-11 ~ 07-17 | `v16-smoke-*`、`v16_8_multitask`、`previous_failed10`、`target_pest_five`、`mixed_multitask_*` 等 20+ 次 | 3–50 | 多为合同通过 | **C** | 已被后续修复取代；仅作历史证据，不入指标 |

> 完整文件清单见 `docs/query_test/*.json` 与 `docs/paper_evaluation/**`；机器索引已列 14 条主记录。

---

## 4. 合并后的对照（同一条标尺）

| 题集 | n | v16 mean | no_tool mean | Δmean | v16 usable | no_tool usable | Δusable |
|---|---:|---:|---:|---:|---:|---:|---:|
| `benchmark_50`（07-16） | 50 | 0.530 | 0.215 | **+0.315** | 68% | 26% | **+42pp** |
| `nl_50_v2` | 50 | 0.710 | 0.245 | **+0.465** | 82% | 28% | **+54pp** |
| `dc_50_v2`（诊断） | 50 | 0.445 | 0.225 | **+0.220** | 52% | 26% | **+26pp** |

**可以下的结论**（仅此三条）：
1. 在英语用户题集上，V16 链路相对裸模型有 **+0.32 ~ +0.47 平均分、+42 ~ +54pp 可用率** 的稳定优势。
2. 该优势在 `diagnostic_challenge` 上缩小到 +0.22 / +26pp——诊断集专挑边界，属预期。
3. **概念类问题上裸模型不输甚至更好**：`benchmark_50` 的 concept 类 v16 mean 0.70 vs no_tool **0.85**（[metrics L33-51](paper_evaluation/initial-v1.0.0/ai_assistant/assistant_user_accuracy_metrics.json#L33-L51)、[L209-226](paper_evaluation/initial-v1.0.0/ai_assistant/assistant_user_accuracy_metrics.json#L209-L226)）；`nl_50_v2` v16 concept 为 0.95（该套 no_tool 概念分未读取）。**链路的价值在数据类问题，不在知识类问题。**

---

## 5. 当前唯一可引用的数字（对外话术基线）

> 截止 2026-10-24，对外只允许引用这两行：

| 口径 | 数值 | 出处 |
|---|---|---|
| 英语用户题集（50 题，冻结） | 平均 **0.53**，可用 **68%**，严格 **46%**，完全正确 **26%**；对照裸模型 **0.215 / 26% / 12% / 6%** | `initial-v1.0.0` + `assistant_user_accuracy_metrics.json` |
| 英语用户题集（50 题，第二代） | 平均 **0.71**，可用 **82%**，严格 **68%**，完全正确 **50%**；对照裸模型 **0.245 / 28% / 16% / 14%** | `dual_english_v2/natural_language` |

两行之间**不可相减**（题集不同代、该代 100 题中 31 题复用早期结果），只能各自与自己历史比。

---

## 6. 不可引用 / 已退役清单

| 对象 | 原因 | 处置 |
|---|---|---|
| 任何 `contract pass_rate` | 只测执行合同 | 只写进工程日志 |
| `correction` 终态 | 非法终态 | 归档标签 |
| 39 题的"提升 X%" | 失败子集 + 均值回归 | 只作护栏 |
| `diagnostic_challenge` 的准确率表述 | 诊断集 | 只写 "diagnostic" |
| `v16_6_router_cases_v1` | Router 已删 | 归档 |
| 20+ 次 smoke/mixed 结果 | 已被修复取代 | 归档，不入指标 |
| `benchmark_50` 的 46% "user_success_rate" | 实为 strict | 引用时必须写 "严格可用率" |

---

## 7. 缺口（决定了当前"可信"仍不完整）

1. **无生产查询日志** → 真实问法分布未知，能力投入无法证伪。
2. **无中文题集** → 用户实际语言场景未覆盖；现有全部基准为英文。
3. **无名字层专项题集**（属级/中文名/缩写/CJK 粘连/脏基因）→ 名字准确性不可测。
4. **密封 100 + 15 题从未运行** → 唯一无偏基准处于悬空状态；且无 runner 引用（全仓 grep 无匹配）。
5. **无漂移断言**：没有"索引 built_at vs 数据变更"的测试；实体/基因索引缓存是**提交进仓库的构建产物**（`entity_index_cache.json` 标注 `2026-09-07`、`normalization_available: false`），部署时不会自动重建。
6. **无延迟 SLO 记录**：43.27s 只出现在一份报告正文里，未进入指标文件。
7. **no_tool 对照组只覆盖两代 NL 50**；39 题与 21 题无对照，故不能算"相对提升"。

---

## 8. 引用模板（写报告时照抄）

```
[题集] <suite> · n=<N> · 冻结=<是/否> · 子集=<是/否>
[v16] mean=<x> usable=<a/N> strict=<b/N> exact=<c/N>
[对照] no_tool mean=<x> usable=<a/N>（仅当同题集同轮运行）
[结论] 仅在本行口径内成立；不与其它代题集相减。
```

---

## 9. 维护规则（新结果如何入账）

1. 新运行完成后，在 §3 增加一行，必须填：日期、题集 ID、n、系统、四指标、合同状态、级、caveat、来源路径。
2. 若为**单例或 n<10**，只能进 §3.3。
3. 若为**合同运行**，只能进 §3.3 并标 C。
4. 若为**失败子集复测**，只能进 §3.1 且必须写 "失败子集"。
5. 每季度重跑一次 `sealed_100` + `sealed_15`（一旦开始就不能回写历史）。
6. 任何新题集必须同时提供：schema_version、配额、语言、评分标准路径、索引 sha256。
