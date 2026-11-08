# AI Assistant 直连 SQL 原型链路规划

- 日期：2026-11-05
- 状态：规划，未开始实现
- 范围：只覆盖公共数据库问答（五张表）；workbench、报告、图谱、多轮追问不在 v0 范围内
- 原则：**不修改现有 AI Assistant 链路的任何代码、路由、缓存和测试组**。原型是独立目录、独立入口、独立测试组；验证通过后再谈合并。

## 0. 一句话目标

用一条独立原型验证一个假设：**让模型只写查询结构、由代码解析并绑定所有值，能否在保留 SQL 覆盖面的同时，把名字错误和漏行降到可接受范围。**

原型要替换的是"意图 → 工具 → 模板 SQL"这一段；Judge、Composer、证据包、claim 校验沿用现有实现，确保对照公平。

## 1. 约束

1. 不碰 `backend/services/ai_assistant/`、`backend/services/ai_service.py`、`backend/api/`、`src/`。
2. 不新增路由，不接入 `app.py`；原型只有命令行入口。
3. 不修改 `backend/ai_indexes_cache/` 和 `backend/config/schema_registry.json`。原型需要的名字修正放在自己的 override 文件里；验证通过后再考虑回灌构建脚本。
4. 不注册到现有测试组；新增独立组 `ai_prototype_unit`，只跑这个组。
5. 数据库只读；单独连接；`statement_timeout`；所有查询走只读事务。
6. 不把别名写进提示词。别名只进数据文件。
7. 不引用现有 Planner/Compiler/Executor 的内部实现；可以 import 纯数据模型和 Judge/Composer。

## 2. 可靠性怎么定义

"可靠"拆成六个可测的量，每次运行都记录。没有这六个数，不进入下一阶段。

| 指标 | 定义 | v0 门槛 |
|---|---|---|
| 安全性 | 写语句、非白名单表、`SELECT *`、超上限导出的次数 | 0 |
| 名字解析 | 100 条提及里，唯一解析 / 歧义 / 未解析 / 错绑 | 唯一 ≥ 95，错绑 ≤ 1 |
| 查询执行 | SQL 执行成功 / 守卫拒绝 / 数据库报错 / 空结果 | 成功 ≥ 90%，拒绝原因可归因 |
| 答案正确 | 12 道题按答案级标准答案评分 | 平均分不低于现有链路同题结果 |
| 可重复 | 同题跑 3 次，SQL 哈希一致率、终态一致率 | SQL 一致 ≥ 70%，终态一致 ≥ 90% |
| 成本与延迟 | p50/p95、LLM 调用数、输入输出字符数 | p95 ≤ 90s，平均 ≤ 现有链路 1.5 倍 |

"错绑"单独定义：解析器给出一个规范值，但该规范值不是人工标注的那个，或人工标注为歧义而系统强行选了一个。

### 停止条件（kill criteria）

出现以下任一情况，停止原型，回到设计讨论，不继续加功能：

- 100 条提及中错绑 > 3；
- 12 道题平均分低于现有链路 0.15 以上；
- 守卫出现任何一次写语句或非白名单表；
- SQL 可重复性低于 50%，导致无法做回归。

## 3. 架构：保留什么、替换什么

```
问题
→ 原型 Planner（1 次 LLM，只出 tasks + answer_requirements）
→ 提及抽取（确定性）
→ 值解析（确定性：别名表 → 库内 distinct 探测 → 未解析）
→ SQL Writer（1 次 LLM：schema + task + 规范值 → SQL + 参数 + 声明）
→ SQL Guard（确定性：只读/白名单/零字面量/声明一致/字段覆盖/上限）
→ 执行 + 结果归一化（确定性）
→ Judge（复用现有实现，1 次 LLM）
   ├─ 够了 → Composer（复用现有实现，1 次 LLM）
   └─ 不够 → 反馈 → SQL Writer，最多 4 轮
```

### 复用（只 import，不改）

| 模块 | 用途 |
|---|---|
| `services.ai_assistant.contracts` | `Task`、`AnswerRequirement`、`EvidenceItem`、`JudgeOutput`、`ComposerOutput` |
| `services.ai_assistant.judge.Judge` | 语义裁决，原样调用 |
| `services.ai_assistant.composer.Composer` | 答案生成，原样调用 |
| `services.ai_assistant.answer_packet` | `build_answer_packet`、`evidence_uses_from_judge`、`fact_atoms` |
| `services.ai_assistant.claim_validator` | 引用与角色校验 |
| `services.ai_assistant.catalog.EvidenceCatalog` | 逻辑字段 ↔ 物理列、表组、枚举 |
| `services.ai_indexes.*` | `EntityIndex`、`GeneIndex`、`ValueIndex` |
| `runtime_env.get_llm_runtime_settings` | 读取同一个模型配置 |

说明：`tools/` 不是 Python 包，没有 `__init__.py`。原型的只读 SQL 安全边界**复制**自 `tools/paper_evaluation/direct_sql_baseline.py`（`validate_sql`、`_strip_sql_literals_and_comments`、EXPLAIN 关系检查），放在 `sql_guard.py` 里，注释里写明来源；再加一组与源文件同样的 accept/reject 用例，防止两份实现漂移。这样只多约 150 行，不依赖跨目录 import，也不改现有文件。入口按现有评测脚本的方式把 `backend` 加入 `sys.path`，再从 `services.*` import。

### 替换（原型自己实现）

- Planner 提示词：只要 task 和 answer_requirements，不要 tool_intents。
- SQL Writer、Guard、Executor、Normalizer、轮次循环、trace。

### 为什么 Judge/Composer 要复用

这是对照实验的控制变量。原型只改"取数"这一段；如果连 Judge/Composer 也换掉，分数变化就说不清是哪一层的贡献。现有 Judge 提示词里"compare evidence.semantic_provenance and source_params"这句话在 SQL 模式下仍然成立，只要原型的证据里填好声明过的 provenance。

## 4. 目录与文件

全部新增，放在 `tools/prototype_assistant/`：

```
tools/prototype_assistant/
  README.md                 # 运行方式、指标口径、与现有链路的关系
  llm_client.py             # 读同一套 env，按 stage 控制 thinking，返回 dict
  types.py                  # SqlPlan / SqlQuery / ResolvedValue / TraceRecord
  planner.py                # 原型 Planner（1 个 task 起步）
  mentions.py               # 提及抽取
  identity.py               # 名字映射加载、override、解析、消歧
  identity_override.json    # 31 行混合/旧属名修正 + 同物异名合并
  identity_map.json         # 由缓存 + override 生成，带 sha256
  schema_view.py            # 给 Writer 的物理 schema 视图（含逻辑名映射）
  sql_writer.py             # 生成 SQL + 参数 + provenance 声明
  sql_guard.py              # 守卫；复制只读边界，再做零字面量等检查
  sql_exec.py               # 只读执行、行/列/字符上限、EXPLAIN 检查
  normalize.py              # 结果 → facts（count/rows/ranked_items/total_count）
  workflow.py               # 轮次、反馈、证据 ID、答案包、trace
  run_cases.py              # 跑题集，写 JSONL
  run_mentions.py           # 只跑提及解析，快
  replay.py                 # 重放已存 SQL，分离模型波动与数据变化
  report.py                 # 汇总指标，生成 markdown
  cases/
    reliability_v0.json     # 12 道题，答案级标准答案
    mentions_gold_v0.json   # 100 条提及
  tests/
    test_guard.py
    test_normalize.py
    test_identity.py
    test_workflow_fake_llm.py
```

测试组注册在 `tests/test_groups.json`：

```json
"ai_prototype_unit": {
  "description": "直连 SQL 原型的守卫、归一化、名字解析与假模型轮次。",
  "paths": [
    "tools/prototype_assistant/tests/test_guard.py",
    "tools/prototype_assistant/tests/test_normalize.py",
    "tools/prototype_assistant/tests/test_identity.py",
    "tools/prototype_assistant/tests/test_workflow_fake_llm.py"
  ]
}
```

## 5. 数据契约

### 5.1 SQL Writer 输出

```json
{
  "task_id": "task1",
  "operation": "rows",
  "tables": ["sigs"],
  "fields": ["target_gene", "knockdown_efficiency"],
  "filters": [
    {"field": "target_pest", "operator": "eq", "param": "pest"},
    {"field": "knockdown_efficiency", "operator": "eq", "param": "kd"}
  ],
  "sql": "SELECT \"Target Gene\" AS target_gene, COUNT(*) AS count FROM sigs WHERE \"Target Pest\" = ANY(%(pest)s) AND \"Knockdown Efficiency\" = %(kd)s GROUP BY 1 ORDER BY count DESC LIMIT 10",
  "params": {
    "pest": {"mention": "小菜蛾", "field": "target_pest"},
    "kd": {"value": "high", "field": "knockdown_efficiency"}
  }
}
```

硬规则：

- SQL 里**没有单引号字符串**；所有值走 `params`。
- identity 字段（`target_pest`、`target_gene`、`reference`）只能通过参数出现。
- 枚举参数用 catalog 的枚举别名校验；数值参数做类型校验。
- 最多 2 条查询；每条查询必须有明确的输出列，不允许 `SELECT *`。

### 5.2 解析结果

```json
{
  "param": "pest",
  "mention": "小菜蛾",
  "status": "resolved",
  "canonical": "Plutella xylostella",
  "raw_values": ["Plutella xylostella"],
  "source": "entity_index",
  "alternatives": []
}
```

`status` 只有三种：`resolved`、`ambiguous`、`unresolved`。`ambiguous` 和 `unresolved` 不执行，进澄清或明确"未找到"。

### 5.3 归一化后的 facts

| 结果形状 | facts |
|---|---|
| 1 行 1 个数字 | `{"count": n}` |
| 1 行多个数字 | 按列名写 `total_count` 等 |
| 两列（值 + 计数） | `{"ranked_items": [...]}` 或 `{"distribution_items": [...]}` |
| 多列多行 | `{"rows": [...], "returned_count": n, "total_count": n}` |

规则：

- 物理列名映射回逻辑名；映射不到的输出列在守卫阶段就拒绝。
- `COUNT(*) OVER () AS __total_count` 取出写进 `total_count`，并从行里删掉。
- 超上限时写 `truncated: true`；没有 `total_count` 时不许把 `returned_count` 当总数。
- 数量上限默认：行 200、输出列 12、单格 2,000 字符；执行时按 `max_rows + 1` 取，判断截断。

### 5.4 trace

每个案例每次运行写一条 JSONL，至少包含：

```json
{
  "case_id": "R-01",
  "run": 1,
  "question": "...",
  "tasks": [...],
  "mentions": [...],
  "resolutions": [...],
  "rounds": [
    {"sql": "...", "params": {...}, "guard": "ok", "exec_ms": 12.3,
     "rows_returned": 10, "truncated": true, "judge": "accepted"}
  ],
  "terminal": "answer",
  "answer": "...",
  "timings_ms": {"planner": 0, "writer": 0, "guard": 0, "exec": 0, "judge": 0, "composer": 0},
  "llm_calls": 3,
  "input_chars": 0,
  "output_chars": 0
}
```

有了这条 trace，任何一次失败都能归到：解析、生成、守卫、执行、归一化、裁决、成文中的某一层。

## 6. 分阶段计划

### P0 冻结与名字层（1–1.5 天）

- 从 `backend/ai_indexes_cache/` 读出 `raw_to_canonical`、`canonical_to_records`，生成原型自己的 `identity_map.json`，带 sha256。
- 写 `identity_override.json`，只覆盖冻结快照里那 10 个字符串、31 行：
  - 混合行拆分（`Myzus persicae, Bemisia tabaci` 等 6 种写法，17 行）；
  - 旧属名（`Meligethes aeneus` → `Brassicogethes aeneus`，`Toxoptera citricidus` → `Aphis citricidus`，`Bactrocera tau` → `Zeugodacus tau`，`Empoasca onukii` → `Empoasca onukii Matsuda`，14 行）；
  - 同物异名合并（`Acyrthosiphon pisum` / `Acythosiphon pisum`）。
- 写 `mentions_gold_v0.json`：100 条提及，覆盖俗名、中文名、旧属名、错拼、混发、家族、带命名人。
- 验收：每个 distinct 原始值要么映射，要么显式标 `unmapped`；100 条提及人工标注完成；运行 `run_mentions.py` 得到第一版解析率。

### P1 骨架与守卫（2 天）

- `llm_client.py`、`types.py`、`schema_view.py`、`sql_writer.py`、`sql_guard.py`、`sql_exec.py`、`normalize.py`。
- 先跑 dry-run：只解析提及、生成 SQL、过守卫，不执行。
- 验收：12 道题生成 12 条 SQL，全部通过守卫；人为构造的 8 条坏 SQL（写语句、`SELECT *`、非白名单表、字面量、多语句、超列数、声明不符、空数组）全部被拒，且拒绝原因正确。

### P2 Judge/Composer 与轮次（2 天）

- `workflow.py`：证据 ID、role、answer packet、调用现有 Judge/Composer、claim 校验。
- 多轮：SQL 哈希去重；数据库错误只修一次；Judge 不足时把 `feedback_state` 交给 Writer；最多 4 轮、单 task 最多 2 次尝试。
- 验收：12 道题端到端跑通；每道题都有 trace；没有未捕获异常；空结果、澄清、越界三种终态都能出现。

### P3 可靠性运行（1 天）

- `run_cases.py --repeat 3`；`report.py` 生成指标。
- 同题对照：同一批 12 道题跑现有链路（只读调用，不改代码），比较答案分、延迟、调用数。
- 验收：六个指标齐全；每个失败都有归因；停止条件全部未触发。

### P4 结论（0.5 天）

- 一页决策备忘：是否进入 30 题扩展、是否把名字表回灌构建脚本、是否加向量兜底。
- 如果不达标，写清楚是解析、生成、守卫还是裁决的问题，以及下一步的最小改动。

总计约 7–8 个工作日。

## 7. 测试资产

### 7.1 12 道题的构成

| 类型 | 题数 | 目的 |
|---|---:|---|
| 名字解析 | 4 | 俗名、中文、旧属名、混发各一 |
| 检索/计数 | 4 | 单表、跨表比较、分页总数、空结果 |
| 解释/数值 | 2 | 按敲低百分比排序、剂量单位不可比时的边界说明 |
| 边界/澄清 | 2 | 歧义物种、越界请求 |

每题带答案级标准答案：必须有的事实、可接受的替代表述、禁止出现的说法、是否允许样例页。首批题先人工写，不从旧题集改写。

### 7.2 100 条提及

- 60 条常用俗名/中文名；
- 15 条旧属名或命名人；
- 10 条错拼或大小写/空格变体；
- 5 条混发或复合；
- 5 条家族（vATPase、dsRNase、Snf7 等）；
- 5 条故意不存在（用于测"未解析"）。

### 7.3 三次重复

- 每题跑 3 次，比较 SQL 哈希、终态、答案。
- 不一致时用 `replay.py` 重放同一 SQL，区分是模型波动还是数据变化。

## 8. 失败归因

报告必须按层归因，不允许只写"答错"：

| 层 | 典型原因 | 记录字段 |
|---|---|---|
| 提及 | 没抽到、抽错片段 | `mentions` |
| 解析 | 未解析、歧义、错绑 | `resolutions[].status` |
| 生成 | 语法错、列不存在、声明不符 | `guard.reason` |
| 守卫 | 字面量、非白名单、超上限 | `guard.reason` |
| 执行 | 超时、类型错、空结果 | `sql_exec.error` |
| 归一化 | 列映射失败、总数缺失 | `normalize.warnings` |
| 裁决 | 该收未收、该拒不拒 | `judge` |
| 成文 | 引用了未接受证据、把页当总数 | `claim_validation` |

## 9. 风险与应对

| 风险 | 应对 |
|---|---|
| 原型 import 的 Judge/Composer 以后被改，原型静默失配 | 原型测试里加一条固定输入/固定输出的契约冒烟；每次运行记录 `ai_assistant` 代码哈希 |
| 数据库漂移，指标不可比 | 每次运行记录 schema sha256、行数、identity map sha256 |
| 模型波动大，看不出改进 | 3 次重复 + SQL 哈希一致率；失败样本用 replay 分离 |
| 别名修正只覆盖 31 行，长尾仍有漏 | 先量未解析率，再决定是否加向量兜底；不提前做 |
| 守卫太严，正常查询被拒 | 拒绝原因全部落 trace；每周看 top 3 原因，调规则不调提示词 |
| 原型变成第二套生产代码 | 只放在 `tools/`，不接路由；验证通过前不 import 进 `backend/` |

## 10. 需要决策的事项

1. **零字面量**是否作为硬规则？它限制了模型写 `'High'`，但换来可校验和可复用。
2. **混合物种行**怎么计数：两个物种各算一条，还是一条复合记录？影响所有 count 题的标准答案。
3. **同物异名合并**的目标拼写：`Acyrthosiphon pisum` 还是 `Acythosiphon pisum`；旧属名用新名还是保留原名做 canonical。
4. **歧义默认**：澄清还是选最高分？建议澄清。
5. **向量兜底**现在做还是等提及级指标出来？建议后者。
6. **对照口径**：12 道题的现有链路结果，用 HTTP SSE 跑还是直接调用 workflow？建议直接调用，减少网络因素。

## 附录 A：守卫检查清单

按顺序，命中即拒，原因写入 trace：

1. 单条 `SELECT`/`WITH`；无分号多语句；无 DDL/DML；无 `pg_catalog`/`information_schema`。
2. 关系名 ⊆ 声明的表 ⊆ 五张表白名单（`EXPLAIN (VERBOSE, FORMAT JSON)`）。
3. SQL 中无单引号字符串；所有值在 `params`。
4. 每个参数有 field；identity 字段只能通过参数；枚举值合法；数值类型正确。
5. identity 参数状态必须是 `resolved`；`raw_values` 非空。
6. 输出列全部能映射到 catalog 概念；答案要求里的字段在输出列或过滤列里出现。
7. 表集合、过滤字段、过滤值与声明一致；声明里的 `from_evidence` 必须是已接受的 binding 证据。
8. 输出列 ≤ 12；无 `SELECT *`；单格 ≤ 2,000 字符；行数 ≤ 200；查询数 ≤ 2。
9. 语句超时 15s；只读事务；连接关闭。

## 附录 B：不做什么

- 不修改现有链路的任何文件、路由、缓存、测试组。
- 不新增前端入口。
- 不把别名写进提示词。
- 不在 v0 做向量兜底、JOIN、workbench、图谱、多轮追问。
- 不用旧题集直接当可靠性题集；旧题集的工具断言在这里没有意义。
- 不为通过某道题改提示词；只改数据、守卫或解析规则，并记录原因。
