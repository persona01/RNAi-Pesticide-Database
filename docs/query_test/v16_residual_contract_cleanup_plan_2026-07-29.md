# V16残余Contract与错误测试标准清除规划

## 1. 目标与边界

本轮目标是删除此前架构整改留下的残余合同、重复gate和错误测试标准，使每项职责只有一个确定性所有者，避免继续通过新增映射或兜底修补链路。

保留：

- 当前英文自然语言题集和链路诊断挑战题集；
- 已冻结的历史运行结果、评审记录和真实用户gold v2；
- 当前PostgreSQL数据源和entity index；
- 默认启用的单一LLM Judge；
- 公共HTTP响应合同和数据库schema。

不保留：

- LLM生成或维护内部requirement ID、revision、mention关联ID的职责；
- 已从生产链路删除但仍被runner、builder或文档认可的终态和路由合同；
- 将执行合同通过率称为准确率的汇总口径；
- 为同一语义在Planner、Requirement、ToolIntent和Compiler中保存多份可冲突表示；
- 正确部分证据因附加合同缺失而被整体丢弃的hard gate。

历史结果文件只冻结归档，不回写、不删除，也不得重新进入当前正式指标汇总。

## 2. 已确认的残余Contract

### P0：直接导致当前真实LLM失败

#### 2.1 `satisfies_requirement_ids`完整残余链

残余分布：

- Planner Prompt要求LLM填写；
- `ToolIntent`允许空值；
- Planner所谓绑定器只检查、不绑定；
- Compiler重复执行非空和存在性检查；
- `ExecutableIntent`继续强制保存ID；
- `EvidenceUse.requirement_ids`存在于合同和测试，但生产路径没有实际消费者。

清除范围：

- 删除Prompt中的requirement ID生成和引用要求；
- 删除`ToolIntent.satisfies_requirement_ids`；
- 删除`Planner._bind_intents_to_requirements()`；
- 删除Compiler中的requirement ID gate和基于ID的scope合并；
- 删除`ExecutableIntent.requirement_ids`；
- 删除`EvidenceUse.requirement_ids`；
- requirement诊断标识如仍需保留，由后端根据任务语义确定性生成，不进入LLM接口。

验收：

- Planner省略全部内部ID时仍可编译并执行；
- grounding工具不能因空ID在规划阶段失败；
- grounding工具不能错误关联answer requirement后仍通过。

#### 2.2 Task revision仍由LLM间接维护

当前Planner仍输出完整`Task`及`revision`，Workflow在后续轮次比较完整requirements；只要模型重述合同但没有提升revision，就触发`V16_PLANNER_TASK_REVISION_REQUIRED`。

清除范围：

- 从Planner输出接口删除`revision`；
- 删除基于LLM revision的硬失败；
- 如果会话状态确需版本号，仅作为Workflow内部状态，由确定性状态变更自动递增；
- 后续轮次只提交语义增量，不要求模型重发并版本化完整Task合同。

验收：

- “首轮grounding、次轮查询”不会因Task重述失败；
- 相同用户问题的语义不变重规划保持同一内部任务身份；
- 真正的用户意图变化由Workflow生成新内部版本。

### P1：高风险语义重复与证据阻断

#### 2.3 字段、筛选、来源和operation存在多份权威

当前同一语义可能同时存在于：

- `AnswerRequirement.field_concepts/scope/source_sets/requested_operation`；
- `ToolIntent.argument_intent`中的字段、scope和table_group；
- `SemanticIntentContract.field_scope/operation`；
- tool名称和ToolSpec capability。

清除原则：

- Planner只提交一份用户语义；
- Requirement、可执行参数、依赖关系和语义provenance均由确定性实现派生；
- 字段只保留一个语义来源，Compiler负责映射为工具字段；
- 用户筛选只保留一个语义来源，执行引用只存在于编译结果；
-来源集合只保留一个语义来源，table identity由Compiler生成；
- operation只保留一个语义来源，工具选择和answer coverage从该语义派生。

需要删除的重复gate：

- Planner内的semantic field scope硬检查；
- Workflow中的`CanonicalIntentValidator`预编译检查；
- 与Compiler重复的字段角色、slot、scope和operator检查；
- 同一错误在Planner、Validator和Compiler中的多套reason code。

验收：

- 一个字段不再要求在Requirement、argument和semantic scope中重复出现；
- 同一个filter不再经过两个scope通道合并；
- source set与table group不再可能互相矛盾；
- Compiler成为唯一的执行前语义校验Module；Runtime Gate只检查运行时状态。

#### 2.4 多任务mention ID仍是LLM内部引用责任

多任务字段必须绑定到自己的子句这一行为应保留，但LLM不应复制catalog生成的mention ID。

清除范围：

- Planner只保留任务局部字段语义；
- 后端根据任务子句和field mention span确定性建立归属；
- 删除“LLM缺少mention ID即拒绝”的合同；
- 保留“字段不得从另一子任务泄漏”的结果约束。

验收：

- 多任务跨子句错误字段仍会被拒绝；
- 正确字段不会因为模型遗漏内部mention ID而失败。

#### 2.5 Grounding被错误作为回答充分性要求

当前选用value-search工具后会自动创建`GroundingRequirement`，覆盖计算又把grounding和answer共同列为mandatory。这会让已经得到正确最终答案的任务因准备性证据形式不足而被判不充分。

清除范围：

- 从用户任务需求合同删除`GroundingRequirement`；
- grounding只作为执行依赖和lineage事实；
- grounding成功与否不得直接进入用户答案的`enough`计算；
- 不再把未完成grounding显示为用户答案缺口。

验收：

- 最终查询证据正确时，缺少单独grounding展示不阻断答案；
- binding evidence仍不能作为answer evidence使用。

#### 2.6 证据角色和处置状态被重复计算

当前角色和状态分别在Executor、覆盖器、Judge、Workflow、`EvidenceUse`和AnswerPacket中重复推断。

清除原则：

- 保留一份不可变执行事实；
- 保留一份最终证据使用决策；
- Executor确定固有角色；
- Judge只判断语义对齐和是否足以支持用户任务，不改写固有角色；
- 删除`ToolUsageHint`和Workflow对accepted/partial的重复拆分；
- AnswerPacket直接消费最终使用决策，不再次推导处置状态。

验收：

- binding evidence不会在任何映射步骤变成answer evidence；
- accepted evidence不会在投影过程中无故降级或消失；
- partial evidence可进入带limitations的用户答案。

#### 2.7 Composer支持性校验充当第二个Judge

当前Composer生成后，Claim Validator再次判断引用和数值语义；失败会触发第二次LLM生成，仍失败则整题error。

清除范围：

- 保留结构安全检查：引用存在、任务归属正确、证据不是failed/rejected/binding；
- 删除数值措辞差异导致整题终止的hard gate；
- 删除Composer二次LLM修复；
- 对不支持的句子只移除该句或降低置信度并报告limitation；
- 已支持的事实必须继续返回，不得因一个无支持句子整体丢弃。

验收：

- 已接受证据中的正确部分始终可见；
- 不支持的数字不会进入最终答案；
- 不再出现`V16_COMPOSER_UNSUPPORTED_CLAIMS`导致无答案的情况。

### P2：路由、状态和死代码残余

#### 2.8 独立LLM Router被重新放入Planner

旧Router虽已删除，但生产入口仍先执行一次`Planner.resolve_route()` LLM调用。PlannerOutput又保留clarification合同，而evidence Planner Prompt禁止clarification，Workflow收到后还会报错。

清除范围：

- 删除独立LLM RouteResolution调用；
- 清除`RouteResolution`、`router_decision`空参数及相关错误码；
- 删除PlannerOutput中的clarification分支和`V16_PLANNER_UNEXPECTED_CLARIFICATION`；
- 概念、数据库、混合和必要澄清由入口处最小确定性能力判断负责；
- 不在Planner内部保留第二套路由职责。

验收：

- 清晰数据库问题直接进入Planner；
- 清晰概念问题不进入数据库执行；
- mixed问题保持原始用户问题，不被路由器重写；
- 无重复LLM分类调用。

#### 2.9 已无调用者的合同

确认删除候选：

- `_synthetic_judge`；
- `UserConstraints.use_existing_evidence_only`及仅测试使用的相关分支；
- 始终为`None`的`router_decision`；
- `detect_explain_request(..., route_resolution=...)`未使用参数；
- 无消费者的`EvidenceUse.requirement_ids`；
- `optional_enrichments`中没有覆盖实现的`related_fields`和`reference_preview`；
- clarification状态中因路由整改失去调用者的重复字段；
- reason mapping、trace字段和序列化字段中仅服务于已删除gate的条目。

每项删除前执行调用者搜索；只有零生产调用者或替代路径已通过测试时才删除。

## 3. 错误测试标准清单

### P0：必须反向改写

1. `test_compiler_rejects_missing_requirement_binding`
   - 错误：把内部ID缺失视为Compiler必须拒绝。
   - 改为：无LLM内部ID仍能确定性编译。

2. `test_planner_rejects_missing_requirement_binding`
   - 错误：把当前真实LLM失败根因固化为正确行为。
   - 改为：Planner接口不包含该字段。

3. `test_requirement_field_does_not_supply_missing_tool_field`
   - 错误：强制字段在Requirement和ToolIntent重复表达。
   - 改为：单一语义字段可被Compiler派生为工具字段。

4. `test_planner_requirement_field_does_not_create_semantic_scope`
   - 错误：继续保护多个字段权威。
   - 改为：只验证最终编译字段与用户语义一致。

5. `test_executable_intent_keeps_requirement_and_provenance_with_call`及`test_compiler_emits_atomic_executable_intent`
   - 错误：强制保留无生产消费者的requirement ID。
   - 改为：ExecutableIntent只保存调用和必要provenance。

6. `test_requirement_ids_must_be_unique_across_categories`
   - 错误：测试LLM可见内部ID组织形式，而不是行为。
   - 改为：如内部诊断仍有ID，只在确定性生成器内部测试稳定性。

7. `test_composer_repair_preserves_the_original_task_and_evidence_context`
   - 错误：把第二次LLM修复固化为必要流程。
   - 改为：不支持的claim不阻断已支持答案。

### P1：保留目标、替换测试Seam

1. 多任务mention测试
   - 保留“字段不得跨任务泄漏”；
   - 删除“LLM必须提供task-local mention ID”；
   - 改测后端确定性子句归属。

2. grounding coverage测试
   - 保留binding与answer角色隔离；
   - 删除grounding属于mandatory answer requirement的标准；
   - 新增“answer正确但没有独立grounding展示仍可完成”。

3. Judge测试
   - 保留默认调用单一Judge、未知evidence ID不得猜测；
   - handcrafted Planner fixture不再手工注入内部requirement ID；
   - 增加真实Planner JSON Schema省略可选字段的重放测试。

4. Route入口测试
   - 当前完全mock `resolve_route()`，不能证明真实合同可执行；
   - 路由清除后改测入口确定性能力判断和原始问题不被改写。

5. gene normalization测试
   - FakeGeneIndex测试保留为unit测试；
   - 不得据此声称当前entity index正确；
   - 增加当前entity index及只读PostgreSQL集成测试。

### P0：评测Runner与指标错误

1. `tools/evaluation/assistant/run_ai_assistant_evidence_v16.py`
   - 删除`correction`合法终态；
   - 删除未实现assertion“无error即通过”的默认分支；
   - 空claims不能自动通过引用检查；
   - `ok=all(contract checks)`只能输出`execution_contract_status`；
   - 不得汇总为accuracy pass rate。

2. benchmark builder
   - 当前正式用例的合法终态中删除`correction`；
   - 历史结果中的correction只作为归档标签读取。

3. 指标Module
   - 删除无修饰的`success`、`headline_success`和题型特异成功阈值；
   - 所有题型统一报告：
     - 平均真实用户得分；
     - 可用成功率：`score >= 0.50`；
     - 严格成功率：`score >= 0.75`；
     - 完全正确率：`score == 1.00`；
   - 题型只分层展示，不改变阈值；
   - diagnostic challenge只能报告诊断表现，不能命名为真实用户准确率。

4. gold标准
   - 保留真实用户gold v2的非穷举、分页和部分得分原则；
   - 不恢复“必须枚举全部记录”或“任一字段遗漏整题记0”；
   - 普通检索与明确count继续使用不同标准。

## 4. 执行阶段

### 阶段A：建立反向回归测试

先将当前错误标准改成预期失败的反向测试，但暂不改生产代码：

- 空requirement ID可执行；
- grounding不进入答案充分性；
-单一字段语义可编译；
- Task重规划不要求LLM revision；
- partial evidence不被Composer整体丢弃；
- contract通过不等于accuracy。

这些测试应在当前代码上失败，作为删除工作的反馈环。

### 阶段B：删除内部ID与revision职责

- 清除requirement ID全链；
- 清除LLM Task revision；
- 清除相关Prompt、schema、validator、trace、reason code和测试fixture；
- 运行阶段A定向测试。

### 阶段C：统一语义来源并收敛Compiler

- 删除字段、筛选、来源和operation的重复表达；
- 移除`CanonicalIntentValidator`预编译路径和Planner重复semantic gate；
- Compiler成为唯一执行前语义校验Module；
- Runtime Gate仅保留依赖就绪、重复执行和用户运行约束。

### 阶段D：清理证据状态和Composer阻断

- grounding降为执行事实；
- 收敛证据角色和最终使用决策；
- 删除Workflow重复accepted/partial分类；
- 删除Composer二次LLM修复；
- 结构错误保留硬拒绝，语义或措辞问题不得整体终止正确部分。

### 阶段E：移除路由与澄清残余

- 删除独立LLM RouteResolution；
- 删除Planner clarification合同；
- 清理重复会话状态、空参数和旧错误码；
- 验证概念、数据库、mixed及真正歧义请求。

### 阶段F：清理Runner和指标

- 从当前runner和builder删除Correction；
- 分离contract诊断与真实用户评分；
- 统一四项正式指标；
- 将mock测试明确标为unit；
- 真实schema、entity index和PostgreSQL测试明确标为integration。

### 阶段G：死代码与文档清查

- 对删除字段和Module执行全仓调用者搜索；
- 删除失去调用者的import、序列化、trace、reason mapping和测试helper；
- 更新`CONTEXT.md`，移除旧Capability Router、Route Resolution、Posthoc Guard等已不符合当前实现的术语；
- 不修改历史结果内容，只在当前索引中标记其schema和指标已归档。

## 5. 验证顺序

1. 阶段A定向反向测试全部通过；
2. V16合同、Compiler、Gate、证据和Composer测试；
3. 当前entity index集成测试；
4. PostgreSQL只读语义测试；
5. 全部后端测试；
6. 前端/SSE响应合同测试；
7. 使用此前保存的21个失败raw trace进行无LLM重放；
8. 随机抽取1个历史失败用例进行一次真实LLM链路核验；
9. 代码冻结后才能运行正式50题；运行后修复进入下一版本，不能覆盖本轮结果。

## 6. 最终验收标准

- Planner输出中不存在内部requirement ID、revision或mention ID引用义务；
- 一个用户语义只有一个权威表示；
- Planner不再承担执行前字段/schema gate职责；
- Compiler不再接收来自多个可冲突语义通道的数据；
- Runtime Gate只承担运行时状态保护；
- grounding缺失不会否决已有正确答案；
- Judge默认启用且只判断语义对齐与充分性；
- binding evidence不可能转为answer evidence；
- 一个无支持claim不会导致整题无答案；
- 当前runner不再接受Correction；
- contract pass rate不再被报告为accuracy；
- 所有题型使用统一的可用、严格和完全正确阈值；
- 历史题集和结果全部保留但不影响当前正式评测。
