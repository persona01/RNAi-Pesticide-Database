# AI assistant 多任务改造规划

## 目标

把当前“单问题、单 plan、单总结”的 AI assistant，升级为支持“单条消息内多个问题”的结构化处理管线。

核心目标不是让模型更自由，而是让系统更可控：

- 能判断一条消息里是否包含多个独立任务
- 能区分任务之间的依赖关系
- 能对确定性问题直接生成执行骨架
- 能对别名、枚举值、字段名做自动 canonical 化
- 能在多任务场景下统一合并结构化结果后，只调用一次总结器生成 Markdown
- 前端仍然只渲染 LLM 输出的 Markdown，不额外增加复杂状态展示

## 最终管线

```text
用户消息
-> 多任务判定
-> 子问题拆分
-> 依赖关系判定
-> 单任务规则提取 / 受约束 planner
-> canonical 化与校验
-> SQL 执行
-> 子任务结构化结果收集
-> 结果合并
-> 统一总结器生成 Markdown
-> 前端渲染
```

## 文件级修改规划

### 1. `backend/services/ai_service.py`

职责调整：

- 在现有单任务流程前增加多任务入口
- 先判断是否进入多任务流程
- 对明确的单任务继续走现有确定性或受约束 planner 路径
- 对多任务场景调用一次拆分器，生成子问题列表和依赖类型
- 复用现有 `PendingClarificationStore`，但澄清状态要扩展到子任务级

需要落地的逻辑：

- 进入多任务前先做轻量 gate
- 对规则可确定的问题直接生成 skeleton
- 对不确定场景才交给 LLM planner
- 不允许 planner 覆盖已经确定的 `operation / tables / select / aggregations / group_by / output_mode`
- 多任务结果只在最后统一交给总结器

### 2. `backend/services/multi_task_decomposer.py`（新增）

职责：

- 识别一条消息是否包含多个独立任务
- 输出子问题列表
- 输出固定依赖类型
- 保留原始顺序
- 允许轻微重写措辞，但不得新增、删减或合并用户明确提出的目标

建议依赖类型：

- `independent`
- `shared_scope`
- `result_dependent`
- `clarification_dependent`
- `postprocess_dependent`
- `comparison_dependent`

### 3. `backend/services/subtask_scheduler.py`（新增）

职责：

- 根据依赖类型调度子任务
- `independent` 可并行，第一版也可以先串行落地
- `shared_scope` 共享已 canonicalize 的 scope
- `result_dependent` 需要前序结果回填后序 skeleton
- `clarification_dependent` 进入待确认状态

### 4. `backend/services/plan_skeleton_builder.py`（新增）

职责：

- 先构造执行骨架，再补槽
- 把 `operation` 当作结果形状，而不是开放语义标签
- 填满基础骨架后，关键槽位可留空待澄清

建议 skeleton 字段：

- `operation`
- `tables`
- `filters`
- `select`
- `aggregations`
- `group_by`
- `order_by`
- `limit`
- `output_mode`
- `pending_slot`
- `resolved_slots`
- `slot_provenance`
- `dependency`
- `subquestion_id`

### 5. `backend/services/query_shape_resolver.py`（新增）

职责：

- 识别有限的执行形状，不去穷举所有自然语言说法
- 先覆盖这几类：

```text
count
list
distribution
rank
compare
lookup
explain
navigate
clarify
```

原则：

- 明确问题可直接落到执行形状时，不再让 planner 自由改写
- 不确定时优先澄清

### 6. `backend/services/pending_clarification_store.py`

职责扩展：

- 从单槽位澄清升级为子任务级澄清状态
- 继续只保留同会话最近一条 `open` 任务
- 自动归一的别名不澄清，直接写入 skeleton
- 用户澄清结果覆盖自动填入值
- 澄清后直接在现有 skeleton 上补齐并执行，不重新规划

建议状态字段：

- `session_key`
- `status`
- `original_query`
- `subquestion_id`
- `candidate_plan_skeleton`
- `pending_slot`
- `candidate_values`
- `resolved_slots`
- `slot_provenance`
- `created_at`
- `expires_at`

### 7. `backend/services/ai_indexes/schema_index.py`

职责强化：

- 继续负责列名 canonical 化和表范围收口
- 保持子表独有字段的表范围约束
- 不再把全局字段错发到不允许的表

### 8. `backend/services/ai_indexes/entity_index.py`

职责强化：

- 负责实体 canonical 化
- 允许少量人工别名扩展
- 仅对高置信度候选自动映射
- 提供来源和分数，方便审计

### 9. `backend/services/ai_indexes/value_index.py`

职责强化：

- 负责枚举值 canonical 化
- `High / Medium / Low / N/A` 作为有序分类处理
- 不允许把效率字段当数值字段做 `AVG / SUM / MIN / MAX`
- 低于阈值不自动填入，进入澄清

### 10. `backend/services/ai_indexes/query_pattern_index.py`

职责定位：

- 只作为 planner 阶段的高价值参考
- 不再单独触发确定性执行
- top-k 候选只用于提示，不覆盖已确定的 operation、table scope 或 canonical slots

### 11. `backend/services/plan_validator.py`

职责强化：

- 验证已确定的 skeleton 字段不被 planner 改写
- 校验别名是否已 canonical 化
- 校验子表独有字段范围
- 校验效率字段的聚合合法性
- 校验多任务中的每个子 plan 都独立合法

### 12. `backend/services/sql_builder.py`

职责强化：

- 仍然只做确定性 SQL 翻译
- 修正多表计数、分组和聚合时的 SQL 形状
- 确保多表聚合不会把 `UNION ALL + GROUP BY` 拼错

### 13. `backend/services/tool_executor.py`

职责强化：

- 保持只执行已验证 plan
- 子任务执行结果要能保留独立元数据
- 结果先结构化保存，再进入合并层

### 14. `backend/services/result_normalizer.py`

职责调整：

- 从单结果规范化升级为多子任务结果规范化
- 输出可供统一总结器使用的合并输入
- 保留每个子任务的结构化结果和附属元数据

### 15. `backend/services/response_synthesizer.py`

职责调整：

- 统一汇总多子任务结果
- 失败文本和 grounded 结果必须分字段保留
- 最终只调用一次总结器
- 返回给前端的主字段仍以 `markdown` 为主

### 16. `backend/services/answer_summarizer.py`

职责调整：

- 只做一次统一总结
- prompt 必须强制：
  - `## Overall Summary`
  - 按子问题分节
  - 保持原始顺序和边界
  - 每节先答案后细节
  - 失败文本只能做推测性补充，不能覆盖 grounded 结果
  - 只有存在失败或推测时，才在对应分节末尾补限制说明

### 17. `backend/api/ai_routes.py`

职责调整：

- 保持现有 `/ai/chat` 和 `/sql/execute` 行为
- 为多任务模式保留统一响应协议
- 不额外拆分前端协议

### 18. `src/components/AIassistant/MarkdownAnswer.vue`

职责：

- 继续作为 Markdown 渲染器
- 不增加多任务状态视觉分层
- 只负责把统一总结器输出的 Markdown 正常渲染出来

### 19. `src/pages/Tools/AssistantPage.vue`

职责：

- 保持现有 Markdown 优先渲染逻辑
- 保留重试卡片
- 不引入额外多任务 UI 复杂度

### 20. `src/components/AIassistant/ChatWidget.vue`

职责：

- 与 `AssistantPage` 保持一致的 Markdown 渲染策略
- 保持现有错误重试行为
- 兼容多任务返回的统一 `markdown`

### 21. `backend/scripts/verify_ai_acceptance.py`

职责：

- 增加多任务回归样例
- 覆盖：
  - 单表计数
  - 单任务规范化
  - 明确多任务
  - 共享 scope
  - result dependent
  - 澄清回填
  - 部分成功
  - 统一 Markdown 输出结构

## 实施顺序

1. 先补 `query_shape_resolver` 和 `plan_skeleton_builder`，锁定单任务确定性路径。
2. 再补 `entity / value / schema` 的 canonical 化和 validator 收口。
3. 然后引入 `multi_task_decomposer` 和 `subtask_scheduler`。
4. 接着改 `result_normalizer / response_synthesizer / answer_summarizer`，实现统一合并与统一总结。
5. 最后补前端兼容和验收脚本。

## 验收标准

- `How many entries do we have in MIGS?` 必须生成 `COUNT(*)`，不能退化成 `LIMIT 50` 明细查询。
- 高置信度别名映射不得触发无意义澄清。
- planner 不能覆盖已锁定 skeleton。
- 多任务结果只调用一次总结器。
- 最终 Markdown 必须保留子问题顺序和边界。
- 失败内容可以推测，但不能伪装成已证实事实。

## 备注

这份规划的前提是先把单任务骨架做稳，再扩展到 DAG。不要把多任务层建立在一个仍然可自由漂移的 planner 上，否则错误会随着子任务数量放大。

## 结构化问题意图判别细则

这一节单独定义 AI assistant 在进入规划层之前，如何把自然语言问题收敛成有限的执行骨架。目标不是穷举所有问法，而是把问题稳定映射到少数可执行形状。

### 1. 意图不是语义分类，而是结果形状

`operation` 不再承担开放式语义分类职责，而只表示用户想要的结果形状：

- `count`
- `list`
- `distribution`
- `rank`
- `compare`
- `lookup`
- `explain`
- `navigate`
- `clarify`

任何无法稳定映射到这些形状的问题，都不应硬塞进某个 operation，而应进入澄清或受约束 planner。

### 2. 规则优先判定，LLM 只补复杂边界

系统先用规则和现有索引判断是否已经足够明确。

直接由规则处理的情况：

- 单表计数
- 单表列举
- 明确分布统计
- 高效靶基因查询
- 已知实体和已知枚举值的标准归一

需要 LLM 介入的情况：

- 同一句里出现多个独立查询目标
- 句子边界不清，规则无法确定是否是多任务
- 结果依赖关系无法被规则稳定判断
- 复杂比较句里，单个结果形状不足以覆盖全部含义

原则是：

- 能确定的，规则直接定
- 不能精确判断的，整句交给 LLM 一次性拆分
- 不额外增加一层专门的依赖判定 LLM

### 3. table scope 的判定

表范围必须显式确认或达到高置信度推断，不能随意默认。

可直接确定的情况：

- 用户明确点出表名，例如 `MIGS`
- 用户实体只能落到单一表
- 问题本身已经限制了子表范围

必须澄清的情况：

- 表范围有多个合理候选
- 只有模糊实体，没有足够的表约束
- 同一句里出现多个子任务，且不同子任务可能落在不同表上

### 4. canonical 化优先于澄清

凡是高置信度可归一的内容，都自动填入 skeleton，不让用户重复确认。

自动填入的对象包括：

- 实体别名
- 枚举值别名
- 列名别名
- 子表可用字段

典型映射：

- `白粉虱` -> `Bemisia tabaci`
- `烟粉虱` -> `Bemisia tabaci`
- `高效` -> `High`
- `application method` -> `Application Method`

自动填入必须保留：

- `source`
- `score`
- `slot`
- `value`

低于阈值的候选不自动补齐，进入澄清或 planner。

### 5. 澄清只问一个关键点

只要系统决定进入澄清，就只问一个最关键的歧义点，不做多选题式追问。

优先级建议：

1. `operation`
2. `table scope`
3. `entity`
4. `value`
5. `column`

澄清结果必须写回后端会话状态，并且只保留最近一次已确认槽位。

### 6. skeleton 先于 planner

确定性查询先构造 `plan skeleton`，再决定是否需要 planner。

必须先锁定的字段：

- `operation`
- `tables`
- `select`
- `aggregations`
- `group_by`
- `output_mode`

允许后续补齐的字段：

- `filters`
- `order_by`
- 复杂联合条件
- 需要用户补充的关键槽位

一旦这些字段被规则层确定，planner 不得改写，只能补复杂边界。

### 7. QueryPatternIndex 的位置

QueryPatternIndex 只作为参考样例和置信度证据，不拥有最终裁决权。

它可以：

- 给 planner 提供相似模板
- 提供查询形状候选
- 帮助复杂表达对齐已有模式

它不可以：

- 单独触发确定性执行
- 覆盖已经锁定的 operation
- 覆盖已 canonical 化的 table / column / value

### 8. 多任务与单任务的分界

多任务层只在明确存在多个可执行目标时启用。

进入多任务流程的信号：

- 多个问号
- 编号列表
- 连词连接的多个独立请求
- 一个句子里同时出现多个不同结果形状

不应拆分为多任务的情况：

- 单任务下的实体并列
- 单个比较任务
- 同一查询目标下的多个过滤条件

多任务拆分后必须保留：

- 原始顺序
- 子问题边界
- 依赖类型

### 9. 规则层与 LLM 的边界

规则层负责：

- 判断是否是单任务还是多任务
- 提取可确定的 operation
- 补齐 canonical slot
- 收口表范围和字段范围
- 识别是否需要澄清

LLM 负责：

- 处理规则无法稳定判定的复杂边界
- 拆分多任务
- 对复杂表达生成受约束 plan

LLM 不负责：

- 覆盖已确定骨架
- 把明确 count 问题改写成明细查询
- 把 canonical 值改回别名

### 10. 结构化判别的最终原则

一句话概括就是：

- `召回可以模糊`
- `归一必须精确`
- `执行必须确定`
- `总结可以组织语言，但不能改事实`

这套边界决定了 AI assistant 的稳定性，也决定了多任务层加入后不会把原有错误放大成更大的系统性漂移。
