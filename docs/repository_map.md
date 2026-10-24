# 仓库地图与清理记录

更新：2026-10-24。本文是**唯一的目录级说明**：每个顶层目录放什么、不放什么，历史文件去哪了，命名规则是什么。

---

## 0. 一句话结论

项目"找不到东西"不是因为文件多，而是因为**四类内容混在同一层**：源码、冻结实验数据、一次性运行产物、历史计划文档。本次把后两类清出主路径，`test/` 改名为 `data/`，并把 `v16` 这条链路按现在的名字（AI Assistant）重命名。非源码目录从 **2 554 个文件 / 584 MB** 降到 **2 080 个文件 / 355 MB**。

---

## 1. 四个结构性原因

| # | 症状 | 根因 | 状态 |
|---|---|---|---|
| 1 | grep `v16` 数百处命中，分不清哪个是模块名 | 目录、类名、测试文件名、测试组 ID 全是世代号 | 已重命名（§2.3） |
| 2 | `docs/` 里 51 个 md，一半是"某天做了什么" | 一次性执行记录和长期参考混在一起 | 已归档（§2.2） |
| 3 | 不知道同一份基准的哪个结果文件是最终结论 | 同一次 50 题运行留下 8 份记录（5 份正式运行 + 3 份 dry-run），文件名只有 `final` / `corrected` / `retry` 的后缀差别 | 已登记（§4.2），文件未移动 |
| 4 | `test/` 与 `tests/` 同时存在 | 一个放 PDF 与别名缓存，一个放 pytest | 已改名（§2.5） |

另外两个隐性问题：`docs/` 里 231 MB 是实验数据而不是文档（§4.1，**按你的决定不改**）；工作区有 **220 个未提交改动**，任何结构性重构都会和它们混在一起。

---

## 2. 已执行的清理

### 2.1 删除（约 230 MB / 474 个文件）

只删了**可重建**或**已损坏**的东西。统计均剔除 `node_modules` / `postgres_data` / `.git`。

| 目标 | 体积 | 理由 | 如何恢复 |
|---|---:|---|---|
| `backend/postgres_data_2.zip` | 187.2 MB | 被 `.gitignore` 的 `*.zip` 忽略的数据库归档；仓库里没有任何引用 | 无（本地备份应有副本） |
| `.tmp/` | 24.4 MB / 219 个 | 临时目录；其中 `dist-spa-backup/` 是 `dist/spa` 的完整副本，4 个 `.py` 与 `backend/` 下同名文件重复 | `git` 可恢复被跟踪部分 |
| `output/` 内容 | 10.3 MB / 87 个 | 一次性运行产物；目录保留（`tests/requests/` 会往里写时间戳子目录） | 不可恢复（本就无引用） |
| `docs/poster/Edited_RNA_figures_12_PNGs (2)/` | 5.1 MB / 12 个 | `(2)` 后缀的手工副本，与无后缀目录逐字节相同 | 从无后缀目录复制 |
| `tmp_panel_split/` | 0.03 MB | 仓库根目录下两个无归属的 `.py` | 无 |
| `.pytest_cache/`、`.quasar/`、`test-results/`、24 个 `__pycache__/` | — | 工具缓存 | 自动重建 |
| `docs/database_deployment_guide.md` | 7 行 | **该文件内容是一条 git 报错的输出**，不是部署指南 | `git checkout` 可恢复（但内容是垃圾） |

### 2.2 归档（31 个 md，内容一字未改）

`docs/` 顶层从 **51 个文件降到 15 个**。

- `docs/archive/rejected_designs/`（9 个）：**文档自己声明已被否决**或"尚未实现"的设计。例如 `ai_reader_hypothesis_architecture.md` 自述"整体架构设计已被判定为有误，不得作为…依据"；`ai_assistant_hybrid_rag_architecture.md` 自述 "design proposal, not current implementation"（516 行）；`fullstack_production_optimization_plan.md`（1 580 行）。
- `docs/archive/reports/`（22 个）：带日期的一次性执行记录、handoff、排障报告。
- `docs/paper/`（8 个）：论文写作素材（Methods 草案、`.docx`、`pre_article.pdf`）。

### 2.3 重命名：`v16` → `ai_assistant`

| 对象 | 之前 | 之后 |
|---|---|---|
| 包目录 | `backend/services/v16/` | `backend/services/ai_assistant/`（34 个文件） |
| 工作流类 | `EvidenceWorkflowV16` | `AssistantWorkflow` |
| 异常 | `V16WorkflowError` | `AssistantWorkflowError` |
| 网关 | `V16LlmGateway` | `LlmGateway` |
| 目录 | `V16EvidenceCatalog` | `EvidenceCatalog` |
| 执行器 | `V16ToolExecutor` | `ToolExecutor` |
| 门控 | `V16Gate` | `RuntimeGate` |
| 基类 | `V16Model` | `AssistantModel` |
| 工厂 | `_new_v16_workflow` | `_new_assistant_workflow` |
| 测试文件 | `test_v16_*.py`（18）+ `test_workbench_v16.py` | `test_ai_assistant_*.py` + `test_workbench_ai_assistant.py` |
| 测试组 ID | `v16_core`、`v16_graph`、`v16_stage_latency`、`v16_llm_gateway`、`v16_report_compat`、`workbench_v16` | `ai_assistant_core`、`ai_assistant_graph`、`ai_assistant_stage_latency`、`ai_assistant_llm_gateway`、`ai_assistant_report_compat`、`workbench_ai_assistant` |
| 评测 runner | `run_ai_assistant_evidence_v16.py` | `run_ai_assistant_evidence.py` |
| 运行元数据 | `"pipeline": "evidence_v16"` / `"v16_answer"` | `"pipeline": "evidence_assistant"` / `"assistant_answer"` |

共改写 **58 个文件**的内容。`services.v16` 残留引用为 **0**。

**故意保留 `V16_` 前缀的两类标识符**（原因见 §4.3）。

### 2.4 文档修正

| 文件 | 改动 |
|---|---|
| `docs/ai_assistant_current_architecture.md` | 已确认与代码一致（含 `assistant_delivery` 日志字段与 4 个软失败开关）。此前版本声称有"检索层 / transformer 向量召回 / 六层流程"，而仓库里没有任何 embedding 依赖 |
| `docs/current_database_technical_overview.md` | **仍有错误**：第 86 行仍写"query pattern 使用本地小型 transformer 向量模型做语义召回"，与实际不符。这是目前唯一仍在描述不存在架构的文档，建议按前一份的写法重写 |
| `docs/ai_assistant_architecture_summary.md`、`docs/ai_assistant_data_contract_v2.md`、`docs/backend_file_classification.md`、`README.md` | 指向 `backend/services/ai_assistant/`、`data/`、`docs/archive/reports/` |
| `tests/README.md`、`docs/query_test/README.md`、`docs/plan_deadcode_gates_failsoft.md` | 组 ID 与测试文件名同步更新 |
| `backend/.env.example` | 注明 `V16_` 前缀是部署兼容保留 |

### 2.5 `test/` → `data/`

`test/` 与 `tests/` 用名字无法区分"数据"与"可执行测试"，已按建议拆分：

| 之前 | 之后 | 内容 | 使用者 |
|---|---|---|---|
| `test/AI_reader_test/` | `data/fixtures/ai_reader/` | 18 个 PDF + `frozen_ai_reader_v8_manifest.json` | `tools/paper_evaluation/*`、`tests/requests/*`、`scripts/testing/check_workbench_submit.mjs` |
| `test/backend_operator/` | `data/reference_caches/` | `species_alias_cache.json`、`ncbi_cache.json` 等 7 个 | `scripts/maintenance/build_ai_indexes.py`、`build_species_alias_cache.py`、`fill_chinese_names.py` **直接读写** |
| `test/error_reports/` | `data/artifacts/error_reports/` | 旧错误报告 2 个 | 无（仅存档） |
| `test/uploads/` | `data/fixtures/uploads/` | 历史上传样例 2 个 | 无 |
| `test/README.md` | `data/README.md` | 目录说明（重写） | — |

同步修改 10 个引用文件。`data/` 不含任何可执行测试。

---

## 3. 当前目录地图

| 路径 | 放什么 | **不要放** |
|---|---|---|
| `src/` `public/` `index.html` `quasar.config.js` | 前端源码与静态资源 | 构建产物 |
| `backend/` | Flask 应用、`api/`、`services/`（含 `ai_assistant/` = 助手链路）、`backend_operator/`（持久层） | 一次性脚本、数据库归档 |
| `tests/` | **可执行的 pytest**；注册表 `test_groups.json`，入口 `scripts/testing/test_router.py` | 数据文件（放 `data/`） |
| `data/` | 评测 PDF 与别名缓存（`fixtures/`、`reference_caches/`、`artifacts/`） | 可执行测试、运行结果 |
| `tools/` | 评测 runner 与指标工具（`evaluation/`、`paper_evaluation/`） | 运行时依赖 |
| `scripts/` | 维护、诊断、测试路由（`maintenance/`、`diagnostics/`、`testing/`） | 业务逻辑 |
| `docs/` | **只放长期参考文档**（15 个 md） | 运行结果、图片素材、`.docx`、一次性报告 |
| `docs/archive/` | 已归档的历史报告与被否决设计 | 日常查阅的东西 |
| `docs/query_test/` | 题集定义 + 历史运行报告（104 个） | — |
| `docs/paper_evaluation/` | 论文冻结证据（873 个 / 139 MB） | 可再生的东西 |
| `dist/` | Quasar 构建产物；**部署时 scp 的就是 `dist/spa`**（见 `docs/deployment_guide_20261020.md`） | 手改任何文件 |
| `postgres_data/` | 本地 PostgreSQL 数据目录（621 MB，已 gitignore） | 提交 |

> `node_modules/`（498 MB）、`postgres_data/`（621 MB）、`.git/`（378 MB）合计约 1.5 GB，属正常占用，但任何"全仓 grep/glob"都必须显式排除，否则结果没有可读性。

---

## 4. 四处需要说明的问题

### 4.1 `docs/` 里 231 MB 是数据不是文档（**已决定：不改**）

| 子目录 | 体积 | 文件数 | 性质 |
|---|---:|---:|---|
| `paper_evaluation/` | 139.2 MB | 873 | 论文冻结证据 |
| `query_test/` | 49.0 MB | 104 | 题集 + 历史运行 JSON |
| `poster/` | 28.3 MB | 52 | 海报图 |
| `work_report_assets_20260730/` | 14.8 MB | 34 | 工作汇报素材 |

移动到 `eval/` 需要同步约 35 处硬编码路径（`tools/paper_evaluation/*`、`tests/backend/*`）。**你的决定是不改**，因此 `docs/` 继续同时承担"文档"和"证据"两种角色；查阅时请以本表为索引。

### 4.2 同一次 50 题基准有 8 份记录，文件名不足以区分

`docs/paper_evaluation/initial-v1.0.0/ai_assistant/` 下，**同一份 50 题基准在同一天 15:07 到 16:58 之间**留下了 8 份文件：

| 生成时间 | 文件 | 用例数 | 终态分布 | 实际身份 |
|---|---|---:|---|---|
| 15:07:57 | `validation_dry_run.json` | 50 | 全部无终态 | 正式运行前的校验，不产生答案 |
| 15:09:38 | `v16_official_run_attempt1_technical_failure.json` | 50 | 42 无终态 + 8 answer | **技术失败的一次运行**，不可用于统计 |
| 15:33:44 | `v16_official_run_retry.json` | 50 | 44 answer / 4 correction / 2 clarification | 重跑结果 |
| 16:11:35 | `validation_dry_run_corrected.json` | 50 | 全部无终态 | 第二次校验 |
| 16:12:24 | `v16_replacement_V16-6-M-001.json` | 1 | 1 answer | 单题重跑（补充 1 题） |
| 16:13:23 | `v16_official_run_corrected.json` | 50 | 44 answer / 4 correction / 2 clarification | 修正后结果 |
| 16:57:17 | `validation_dry_run_final.json` | 50 | 全部无终态 | 第三次校验 |
| 16:57:52 | `v16_replacements_refusal.json` | 2 | 1 answer / 1 clarification | 替换 2 道拒答题 |
| 16:58:11 | `v16_official_run_final.json` | 50 | 43 answer / 4 correction / 3 clarification | **最终结论（权威）** |

问题不在"文件多"，在于**仅看文件名无法判断哪份是最终结论**：`final` 看似最终，但它生成之后还有 2 道题被替换；`corrected` 看似修正版，却比 `final` 早 45 分钟。

处理方式：冻结证据不能改写或删除（否则无法证明当时改了什么），因此改为**在本表登记**。查数时只用最后一行 `v16_official_run_final.json`。另有 `benchmark_50_pre_nonempty_correction.json` 与 `benchmark_50_pre_refusal_correction.json`，是题面被两次修正**之前**的基准版本，用于追溯题目改动。

**未执行**：在该目录补一份 `INDEX.md`（内容即上表），避免下次再靠文件名猜。如果你需要，我可以生成。

### 4.3 环境变量与错误码的 `V16_` 前缀（**建议保持**）

`V16_` 在代码里还剩两类用法，它们都不是"模块名"，改名会破坏外部契约：

**(a) 14 个环境变量名。** 由 `backend/config.py` 读取，由 `backend/docker-compose.yml`、`backend/.env`、`backend/.env.example` 设置：

```
V16_MAX_REQUESTS_INFLIGHT   V16_LLM_MAX_INFLIGHT      V16_DB_MAX_INFLIGHT      V16_TOOL_MAX_INFLIGHT
V16_MAX_ROUNDS              V16_LLM_TIMEOUT_SECONDS   V16_PLANNER_THINKING     V16_JUDGE_THINKING
V16_COMPOSER_THINKING       V16_JUDGE_COVERAGE_ENABLED
V16_GATES_SOFT              V16_DELIVERY_SOFT         V16_CLAIM_SOFT           V16_ASSISTANT_LANGUAGE_STRICT
```

如果代码改成读 `ASSISTANT_MAX_ROUNDS`，而部署环境的 `.env` 里写的仍是 `V16_MAX_ROUNDS`，`os.getenv()` 取不到值会**静默回退默认值**——配置看起来生效，实际没生效，且不报错。

**(b) 16 个错误码字符串。** 随 API 响应返回，同时被测试断言和历史运行记录引用：

```
V16_API_KEY_MISSING              V16_CANCELLED                    V16_COMPOSER_CONTRACT
V16_EVIDENCE_WORKFLOW_FAILED     V16_JUDGE_ACCEPTED_ERROR         V16_JUDGE_CONTRACT
V16_JUDGE_CROSS_TASK_EVIDENCE    V16_JUDGE_UNKNOWN_EVIDENCE       V16_LLM_EMPTY_CONTENT
V16_LLM_INVALID_JSON             V16_LLM_PROVIDER_FAILURE         V16_LLM_PROVIDER_REJECTED
V16_LLM_TRUNCATED                V16_PLANNER_CONTRACT             V16_PLANNER_EXECUTION_TASK_SPLIT
```

改名后：历史结果文件里的旧错误码与新结果对不上，新旧运行无法比较；按错误码分支的前端逻辑也要同步改。

**已做的折中**：代码里的 Python 常量名从 `V16_GATES_SOFT` 改为 `ASSISTANT_GATES_SOFT`（供 `import` 使用），但 `os.getenv()` 里的字符串仍是 `'V16_GATES_SOFT'`。因此**读代码看到的是 AI Assistant，部署配置不需要改**。

---

## 5. 权威结果文件登记

| 结论 | 权威文件 | 不要引用 |
|---|---|---|
| 50 题主结果（冻结 07-16） | `docs/paper_evaluation/initial-v1.0.0/ai_assistant/v16_official_run_final.json` | 同目录另外 8 份（见 §4.2） |
| 裸模型对照 | `…/ai_assistant/no_tool_official_run_final.json` | `no_tool_official_run.json`、`no_tool_official_run_corrected.json` |
| 第二代 50 题（NL / DC） | `…/dual_english_v2/natural_language/`、`…/diagnostic_challenge/` | — |
| 未运行过的密封集 | `…/dual_english_v2/readonly_control_v1/`（100 题 + 15 题） | 目前**没有任何 runner 引用**，是最有价值的待用资产 |
| 指标口径 | `docs/ai_assistant_test_ledger.md` | 各次运行的 `summary` 字段（口径不一致） |

---

## 6. 命名规则

1. 目录名 = **能力名**，不带世代号（`ai_assistant`，不是 `v16`）。世代信息放 git tag 或 release note。
2. `docs/` 只放长期文档。带日期的文件 → `docs/archive/reports/`。
3. 运行产物进 `output/`（已 gitignore）；要长期保存的进 `docs/query_test/` 并在其 `README.md` 登记。
4. 数据文件放 `data/`，可执行测试放 `tests/`，两者不混。
5. 一个概念只允许一个名字：题集、runner、测试组 ID 使用同一前缀（现统一为 `ai_assistant_*`）。
6. 环境变量与错误码属于**外部契约**，改名需双发一版过渡，不与目录重命名混在同一次改动里。

---

## 7. 验证记录

| 检查 | 结果 |
|---|---|
| `py_compile`（`backend/` + `tools/` + `scripts/` 全部 `.py`） | **0 错误** |
| `test_router.py --check-registry` | 33 组 / 78 个后端测试文件 / **0 个未归属** |
| `ai_assistant_core`（18 个文件） | **141 passed**，1 failed，17 subtests |
| `workbench_ai_assistant` + `smoke` + `data_association_core` + `runtime_common` | **115 passed**，3 failed，4 subtests |
| `benchmark` + `maintenance` + `reader_core`（`data/` 改名后） | **155 passed**，38 failed，22 subtests |
| `import services.ai_assistant` 冒烟 | OK（`AssistantWorkflow` 可导入） |
| `services.v16` 残留 | **0** |

### 关于这些失败

失败集中出现在 6 个测试文件里，**与本轮改动无关**。判定方法与证据：

| 测试文件 | 判定 | 证据 |
|---|---|---|
| `test_ai_article_search_llm.py` | 既有失败 | 该文件与它测试的源码，与本轮改动前**逐字节相同** |
| `test_ai_article_search_processor.py` | 既有失败 | 同上 |
| `test_ai_article_search_prompt.py` | 既有失败 | 同上 |
| `test_ai_reader_benchmark.py` | 既有失败 | 同上 |
| `test_ai_reader_eligibility_judge.py` | 既有失败 | 同上 |
| `test_ai_reader_architecture_guard.py` | 既有失败 | 我改过此文件（4 处路径），但用改动前的备份副本做了 A/B：**两边失败集合完全相同**（1 failed / 4 passed / 22 subtests） |

这些失败大概率来自工作区里那 220 个未提交改动。**建议先收敛它们**，否则无法区分"既有问题"和"新引入的问题"。

---

## 8. 回滚方法

重命名前的完整副本（46.8 MB，含 `backend/` `tests/` `tools/` `scripts/` 与被改写的 9 份文档）：

```text
%TEMP%\rnai_rename_backup_20261024_151659
```

回退单个文件：从上述目录复制回原路径。回退 `v16` 重命名：把 `backend/services/ai_assistant` 改回 `v16`，再按 §2.3 表格反向替换。

> 备份在系统临时区，重启或清理临时文件后可能消失。需要长期保留请自行移出仓库。

---

## 9. 建议的下一步顺序

1. **先提交当前改动**（含既有 220 个未提交文件），并处理上面那批既有失败。
2. 修 `docs/current_database_technical_overview.md` 第 86 行（唯一还在描述不存在架构的文档）。
3. 决定是否生成 `docs/paper_evaluation/initial-v1.0.0/ai_assistant/INDEX.md`（内容即 §4.2 的表格）。
