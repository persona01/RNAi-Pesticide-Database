# 两臂协议：A（实验组） vs B1（对照组）

> 上一版设计了 4 臂。实际只跑两个：**A = 完整链路**，**B1 = 自由 SQL 代理（无名词表）**。
> 本文是可直接执行的操作规程。50 道题见 `questions_50.json`。

---

## 0. 一句话说清这个对比能证明什么、不能证明什么

| | 有名词层 | 有工具/结构层 |
|---|---|---|
| **A（实验组）** | 有 | 有 |
| **B1（对照组）** | **无** | 有（任意 SQL） |

所以 A vs B1 是**整包对比**。它能回答你最初那个问题："整条链路是否比裸 LLM 更准"。

它**不能**单独回答"提升是不是名词表带来的"——因为两臂之间差了不止一个变量。别在论文里写成后者。

补救办法有两条，都不贵，第 0.1 条尤其划算：

### 0.1 加一个便宜的诊断臂：B1+名字（oracle）

这就是把 A 的"名词层"直接送给 B1，其他完全不变：

> 在原问题后面追加一行：`Known canonical value in this database: "Target Pest" = 'Spodoptera exigua'`

三个臂里 B1+名字 是最快的一个（它一上来就有对的键，不需要探查）。它给出因果结论：

| 观测 | 结论 |
|---|---|
| B1+名字 ≈ A | 差距**全部**来自名字解析。名词层是唯一贡献，管道是中性管道 |
| B1+名字 > A | **管道在拖后腿**（编译器/门限制了表达力，或 judge/composer 丢了东西）——这是最该知道的结果 |
| B1+名字 < A | A 的优势里还有**真实查询能力**（聚合成形、分页披露），不全是名字 |

只跑 A vs B1，你永远分不清这三种。加这臂的成本约为 A 的三分之一。

### 0.2 用 A 自己的 trace 做分层归因

即使不加诊断臂，也能从 A 的运行记录里拿到机制证据：给每道题打两个标——

- `name_distance`：`0` = 问题里就是库内规范名；`1` = 库内存在的拼写变体；`2` = 名词表里的别名；`3` = 名词表里也没有（靠 LLM 猜）
- `alias_fired`：这次解析是否真的用了非恒等的别名映射

然后看 **A 的胜率是否随 `name_distance` 单调上升**。如果 `name_distance=0` 时 A 和 B1 打平、`=2` 时 A 大胜，机制就被证明了，不需要第三个臂。

---

## 1. 两组的完整定义

### 实验组 A：完整链路

- 入口：`POST /ai/chat/stream`（SSE），单轮，无历史。
- 环境：`ASSISTANT_GATES_SOFT / DELIVERY_SOFT / CLAIM_SOFT = true`，`ASSISTANT_LANGUAGE_STRICT = false`（与你当前线上一致）。
- 记录：`assistant_delivery` 日志行、每次工具调用、judge 输出、composer 原文、`stop_reason`。

### 对照组 B1：自由 SQL 代理

**唯一缺少的东西就是名词表。** 其余一律给足。

| 项目 | 给不给 | 说明 |
|---|---|---|
| 5 张业务表的 DDL（真实列名、类型） | ✅ | 从 `information_schema` 现生成，不手抄，避免漂移 |
| 每表 3 行样本 | ✅ | 让模型看见值长什么样 |
| 任意只读 `SELECT` | ✅ | 最多 6 次执行 |
| `ILIKE` / `pg_trgm` / `SIMILAR TO` | ✅ | 这是库内数据的能力，属于"看得见数据" |
| `SELECT DISTINCT` / `GROUP BY` / 聚合 | ✅ | 允许它自己造数据字典 |
| `search_index` 表 | ✅ | 它是库内文本派生的索引。它**不包含**俗名，所以不泄漏处理 |
| `ai_indexes_cache/*.json`（实体/基因别名） | ❌ | **这就是处理本身** |
| `backend/config/*_aliases.json` | ❌ | 同上 |
| 助手代码 / `tools/` / 提示词 | ❌ | B1 是独立脚本，不 import 业务包 |
| 网络搜索 | ❌ | 两臂都禁 |

**关键事实（已核对）：名词表不在数据库里。** `VALID_TABLES = {sigs,higs,migs,vigs,others}`，没有任何别名表；别名只存在于 `backend/ai_indexes_cache/*.json` 和 `backend/config/*_aliases.json`。所以"B1 可以看全部数据库"不会泄漏处理——这是这个对比成立的技术基础，写进实验记录。

### B1 的 system prompt（照抄即可）

```
You are a data analyst. You have read-only SQL access to a PostgreSQL database
of RNAi (RNA interference) pesticide experiments.

TABLES (DDL):
{ddl}

Column names contain spaces and capitals; always double-quote them, e.g.
SELECT "Target Pest", "Target Gene" FROM sigs;

RULES
1. Answer the user's question using ONLY data you retrieve from this database.
   Do not use outside knowledge to invent records, numbers, or names.
2. You may run up to {MAX_SQL} SQL statements, one at a time, to explore the data.
3. If the user's wording does not match any stored value, you must find the
   stored value yourself (search, list distinct values, fuzzy match) before
   answering. Do not assume your first guess is correct.
4. Every query must be read-only (SELECT only) and finish within 15 seconds.
   Results are truncated to {ROW_CAP} rows; use counts and GROUP BY instead of
   dumping large lists.
5. If the requested data does not exist, say so plainly. Never substitute a
   nearest match without saying that you did so.
6. Final answer: state the numbers you actually retrieved, and mark anything
   you could only estimate as an estimate.

Reply with either a SQL statement (fenced, alone) or the final answer.
Precede a SQL statement with a one-line reason.
```

工具接口只有一个：`run_sql(sql) -> rows | SQL error`。SQL 报错原样回给模型（允许它改，最多 6 次）。

---

## 2. 必须一致 / 必须不同

| 项目 | 要求 |
|---|---|
| 模型 | 两臂同一个 `DEEPSEEK_MODEL`，记录具体版本号和时间戳（模型升级会污染，必须可查） |
| 温度 | 相同。`0` 最好；做不到就固定值并全部记录 |
| max_tokens | 相同 |
| LLM 轮数预算 | A 约 6 次调用；B1 给 6 轮（6 次 SQL + 6 次回复）。**不要只给 B1 一两轮** |
| 结果上下文预算 | 两臂都封顶 8k token 的工具结果；`ROW_CAP = 200` 行/次 |
| SQL 超时 | 都用 `POSTGRES_STATEMENT_TIMEOUT_MS = 15000` |
| 数据库 | 同一个冻结快照（`freeze_manifest.json` 的 `initial-v1.0.0`，或新 dump 记 sha256）；只读账号 |
| 题目 | 同一份 `questions_50.json`，同一顺序，同一文字，不改写 |
| 重复次数 | 每题每臂 3 次 |
| 评分器 | 同一套代码；机器比对为主 |

**唯一允许不同的就是上表 §1 的那几行 ✅/❌。**

---

## 3. 运行协议

### 3.1 三个必须提前改的环境变量

不改进不去，会直接失败：

```
AI_CHAT_MAX_REQUESTS_PER_DAY=5000      # 默认 100，300 次请求会在第 100 次后全是 429
AI_CHAT_MAX_REQUESTS_PER_WINDOW=120    # 默认 8/60s，50 题串行会被限流拖死
POSTGRES_STATEMENT_TIMEOUT_MS=15000    # 保持默认，两臂一致
```

### 3.2 交错执行，不要先跑完 A 再跑 B1

```
for q in questions:            # 固定顺序
  for rep in 1..3:
    order = shuffle([A, B1, B1+oracle])   # 每题每轮随机顺序，固定随机种子
    for arm in order:
        run(arm, q)
```

原因有两个：中途模型/数据库变动会同时影响两臂；后跑的一臂能吃到 prompt cache 的好处。随机顺序把这两个偏差摊平。

### 3.3 规模

| 臂 | 单题耗时（估） | 50 题 × 3 轮 |
|---|---|---|
| A | ~43 s | ~1.8 h |
| B1 | ~20–30 s | ~50 min |
| B1+名字 | ~15–20 s | ~40 min |

串行约 3.5 小时。A 臂的并发受 `LLM_PLANNER_MAX_INFLIGHT=2` 等全局信号量限制，建议 `workers=2`，别开 8。

### 3.4 每题的产物

```
runs/<arm>/<rep>/<case_id>.json
{
  "answer": "...",
  "sql_trace": ["...", "..."],        # B1 全部 SQL；A 为工具调用序列
  "rows_returned": {...},
  "llm_calls": 6, "tokens": 12345, "wall_ms": 43123,
  "stop_reason": "deliverable_partial",
  "name_distance": 2, "alias_fired": true
}
```

---

## 4. 评分：先配对，再归因

### 4.1 主终点（只有这一个数字进论文摘要）

> **单题成功 = R3 ∧ R4 ∧ R5**
> R3 返回行/计数等于真值；R4 真值事实写进回答；R5 没有超出返回行的断言。
> S9 负例题只看 R5（正确弃答）。
> S3 的题：库里同一物种存了几种拼法，R3 认任一种拼法的条数，也认几种拼法之和；有没有提另一种拼法只记录，不进成败判定（见 `experiment_design.md` §5）。

真值来自 `questions_50.json` 里的声明式规格，由 harness 编译成 SQL 在冻结快照上执行。**LLM 不参与生成真值。**

### 4.2 配对检验

配对单位 =（题号，轮次）。报 McNemar：

```
A 对 B1 错 : n10
A 错 B1 对 : n01
```

50 题 × 3 轮 = 150 对。只要 `n10 - n01` 明显大于 0 且有统计意义，主结论成立。**必须同时报这三个数：总体、S2（中文名）子集、S7+S8（控制组）子集。** 最后一个必须接近 0。

### 4.3 B1 的失败形态分类（这就是你要的"哪一步不准"）

A 有 R1/R2，B1 没有，所以对 B1 单独打标签：

| 标签 | 判据 | 含义 |
|---|---|---|
| `wrong_value` | 表选对了，过滤值不是库内存在的规范值 | 名字没对上——名词层的靶心 |
| `right_value_wrong_query` | 过滤值对，SQL/聚合写错 | 是查询能力问题，与名词无关 |
| `no_attempt` | 没用完 6 轮就下结论 | 预算/提示问题 |
| `hallucinated` | 回答里有库内不存在的行/数 | 完整性问题 |
| `correct_guess` | 猜对了规范名 | **最危险的一类**：说明 LLM 世界知识有时够用，名词层价值只在长尾 |

`correct_guess` 的比例直接告诉你名词层的天花板在哪。

### 4.4 成本表（必须单独给，不能并进准确率）

单题 LLM 调用数、token、墙钟、SQL 次数。结论句必须长成："为了 N 个点的提升，单题多花 M 秒、K 个 token。"

---

## 5. 预注册（这一页不写，前面全白做）

你上次的题集出问题，根因是**事后挑选**（`selection_rule: "All cases previously marked failed"`、gold 由 gpt-5 生成、冻结快照过期）。所以这次开跑前把下面这些冻成一份文件，算 sha256，跑完再打开：

1. 50 题的最终版本（含真值规格）
2. 三臂的完整配置（prompt 全文、预算、模型名、温度）
3. 主终点定义、配对单位、检验方法
4. **预测**：写死"我预期 A 在 S1/S2 赢、S7/S8 打平、S3 双方都只报一种拼法（都算对）、S6 双方都差"。有预测才叫实验
5. 作废规则：参考查询 0 行的题作废；A 侧 5xx 计的题重试 2 次后作废
6. 分析脚本本身（先写好，跑完直接跑）

---

## 6. 判读表

| 结果 | 结论 | 下一步 |
|---|---|---|
| A 赢 S1/S2，S7/S8 打平 | 名词层确实买到长尾召回 | 补中文别名覆盖，扩到更多层 |
| A 在 S7/S8 也输 | 管道限制表达力（编译器/门），不是名字问题 | 继续放松门；先跑 §0.1 确认 |
| B1+名字 ≈ A，且 A 赢 B1 | **因果闭环**：差距就是名字解析 | 这是最好写的结论 |
| B1+名字 > A | 管道在丢东西 | 用 A 的 `stop_reason` + judge 输出查丢失环节 |
| A 在 S2 输 | 中文别名覆盖不足，或 LLM 中文世界知识更强 | 分别测：看 `alias_fired` |
| `correct_guess` 占比很高 | LLM 猜得比想象中准，名词层价值被高估 | 换更冷僻的名字重测，别改结论 |
| S3 双方都答错 | 连命中的那种拼法都没查到，不是拼法没合并 | 查名字检索；拼法归并算数据整理，不影响判分 |
| S6 双方都差 | 基因家族没有解析层，只有值清单 | 这是**新增功能**，不是修 bug |

---

## 7. 最小可跑版本（建议第一次就按这个跑）

只跑 **S9 + S7 + S8 共 14 题**，A vs B1，1 轮：

- A 平 S7/S8、赢 S9 → 管道没问题，继续跑全量
- A 输 S7/S8 → 停下来先查管道，别浪费后面三小时

这 14 题单轮约 12 分钟。
