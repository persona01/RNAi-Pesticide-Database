# AI Reader 上一次测试结果与设计疑问

## 文档目的

本文档汇总上一次 AI Reader 测试中可以直接核对的结果、当前 research agent 的实际设计，以及对结果的质疑。文档将事实、实现现状和待裁定问题分开，不把尚未验证的原因分析写成结论。

## 一、测试范围与来源

| 项目 | 记录 |
| --- | --- |
| 测试对象 | Ji 等，*Chromatin-Remodelling ATPases ISWI and BRM Are Essential for Reproduction in the Destructive Pest Tuta absoluta* |
| 论文标识 | *International Journal of Molecular Sciences* 23(6):3267，DOI: 10.3390/ijms23063267 |
| 本次运行方式 | 使用上一次生成的 `paper_02_graph.json`；未重新读取论文，未重新进行 PDF 抽取 |
| 证据图 | `docs/paper_evaluation/ai_reader_deepseek_v4_repeat_20260909/paper_02_graph.json` |
| 图规模 | 323 个节点、316 条边、308 个来源记录 |
| 运行目标 | 在现有证据图上执行 AI Reader research agent 链路 |

## 二、上一次测试的实际结果

运行状态为 `succeeded`。链路完成 7 个步骤，收集到 2 个 Evidence Unit，并生成了研究方向及后续设计对象。

| 指标 | 结果 |
| --- | --- |
| Evidence Unit | 2 条，分别对应 TaISWI 和 TaBRM |
| TaISWI | *Tuta absoluta*；0.6 µg/雌性蛹；72 h；相对 mRNA 报告值 45.39% ± 13.14%；表型为卵巢发育、繁殖力、孵化率和雌虫寿命下降 |
| TaBRM | *Tuta absoluta*；0.6 µg/雌性蛹；72 h；相对 mRNA 报告值 35.32% ± 11.35%；表型同上 |
| 序列状态 | 两条记录的 dsRNA 序列均为 `not_reported`；没有可直接使用的 RNA sequence 节点 |
| 实验结构 | 抽取结果中的 `experiments=0`、`arms=0`；存在 19 项未决项 |
| 证据状态 | 两条 Evidence Unit 的 `validation_status` 均为 `needs_review` |
| 研究评估 | `research_assessment.status = eligible`；这表示当前结构化准入检查通过，不等于生物学事实已经验证 |

测试链路产生的对象顺序为：

1. 初始用户问题，作为搜索种子；
2. Evidence organization，记录证据分组和覆盖缺口；
3. Comparative analysis，记录描述性比较；
4. 基于证据的 grounded question，包含具体来源、观察和未决归因；
5. Hypothesis，提出构建/靶区差异的探索性假设；
6. Research direction，类别为 `construct`；
7. Optimization design，提出比较已报告靶标并补齐序列和条件。

由于服务层执行了反馈轮次，方向对象出现了 2 个 revision。最终方向的核心内容是：

> 比较 TaISWI/TaBRM 的靶区和构建差异，在匹配剂量和暴露条件下恢复并核验序列后再选择构建改动。

## 三、当前 agent 设计的实际机制

### 3.1 证据进入链路

- `start_agents` 先创建用户问题，并固定发起一次 `document -> evidence_variant` 的初始 graph query。
- `EvidenceOrganizationAgent` 按 `target_gene`、`target_pest`、`application_method` 和 `delivery_material` 分组。缺失字段只被标记为 `not reported`，不会自动生成新的查询意图。
- `ComparativeAnalysisAgent` 对已返回 Evidence Unit 的字段做描述性分桶，写入 `shared_patterns`、`differences`、`condition_constraints`、`alternative_explanations` 和 `indistinguishable_parts`。
- `HypothesisDesignAgent` 在发现任意带 `target_gene` 和 `source_details` 的来源记录后，即可生成 grounded question、hypothesis、direction 和 design。

### 3.2 方向生成的约束

| 约束 | 当前实现 |
| --- | --- |
| 起点 | grounded question 必须引用 Evidence Unit，并保存 `source_excerpt`、`locator`、`observation`、`epistemic_status` 和 `conditions` |
| 支持 | `hypothesis.evidence_for` 和 `direction.required_evidence_refs` 必须指向已发布 Evidence Unit，或指向有完整 provenance 的外部/工具结果 |
| 反证 | 预测结果不能完全相同；批评字段需要 `target_claim`、`basis`、`affected_layer` 及三种不同后果 |
| 规则包 | 方向必须携带固定 `rule_version`、每个 `original_condition` 的 `rule_check`，以及 mandatory `unresolved_questions` |
| 准入 | 只要某个 direction 通过 `validate_direction`，整次研究评估即可标记为 `eligible` |
| 缺口表达 | 缺失序列、处理组和实验条件可以进入 `unresolved_conditions`，但当前结构不要求它们先触发工具调用 |

### 3.3 当前工具边界

| 工具 | 当前输入与输出边界 |
| --- | --- |
| `local_sequence_alignment` | 输入必须是已有的 `querySequence`；可在指定数据库和 RNA pesticide/target mRNA 字段上做局部比对，返回 score、identity、alignment length、坐标、错配/缺口等。序列相似性本身不被视为脱靶或效能事实。 |
| `external_retrieval` | 只允许 PubMed 和 Crossref；主要返回标题、摘要、元数据或 excerpt。当前实现不提供论文补充材料、NCBI 核酸记录或全文序列恢复路径。 |
| `graph_query` | 只能使用已注册的固定路径模板；EvidenceOrganizationAgent 是图查询意图的唯一声明方；查询结果进入 Evidence Workspace。 |

## 四、用户提出的结果问题

当前结果被质疑的重点不是“是否有一个方向”，而是方向是否真正产生了新的科学信息。

1. 没有指出 TaISWI/TaBRM dsRNA 的实际靶区。该信息原则上应当由论文来源、补充材料、accession 记录和内部序列工具进一步追踪。
2. “区分性预测”仍停留在“匹配条件后效果仍存在或消失”这类抽象表述，缺少具体序列、靶区坐标、命中对象、匹配程度和可观测终点。
3. 理想的探索结果应能暴露新的候选事实，例如：
   - 同一 dsRNA 在其他转录本或物种中存在较高匹配，提示潜在脱靶或更适配的施药对象；
   - 在目标转录本上找到精确匹配区，提示在当前测试条件之外可能存在更高效的构建。
4. 需要判断问题究竟来自证据图内容、agent 的调用顺序、工具可达性、模型提示约束、方向准入条件，还是这些因素的组合。

## 五、尚未裁定的竞争解释

以下内容只记录待验证的设计解释，不把其中任何一项宣布为根因。

| 待验证解释 | 需要检查的直接证据 | 若成立的表现 |
| --- | --- | --- |
| 信息收集没有被触发 | 检查组织阶段是否生成 `query_intents`，是否创建 graph query、external retrieval、scientific compute 请求，以及这些请求是否进入运行记录 | 方向生成早于关键序列或关联证据收集 |
| 信息已经收集但没有进入方向输入 | 检查工具结果是否完成、是否有 `result_refs`、模型上下文是否包含结果、direction 是否引用这些结果 | 运行记录中有工具结果，但方向仍只引用 Evidence Unit |
| 工具输入起点设计过窄 | 检查工具是否只能接受 `querySequence`，是否支持 accession、gene、document source 或补充材料作为入口 | 即使发现缺口，agent 也无法从现有字段生成有效工具请求 |
| 方向准入只验证形式 | 检查 `validate_direction` 是否要求具体命中、坐标、物种、identity/coverage 或可测终点 | 通用构建建议能够通过 `eligible` 检查 |
| 测试证据本身不足 | 核对论文抽取是否确实没有序列、experiments 和 arms，以及来源定位是否覆盖正文和补充材料 | 任何方向都只能先提出信息恢复或条件补全任务 |

## 六、需要审查的设计问题

1. 当规则包要求核对“原始 RNA 序列、转录本坐标、长度、构型、链向及序列来源”时，系统是否把这些字段缺失转化为可执行的检索请求，而不只是写入 `unresolved_conditions`？
2. agent 是否拥有从 gene/accession/source locator 到 sequence retrieval 的入口，还是只能在已有 `querySequence` 上运行局部比对？
3. 外部论文、补充材料、数据库记录和工具结果是否以带类型、来源、条件和版本的形式返回，并被下游 hypothesis/direction 显式引用？
4. 方向的“区分性预测”是否要求具体到可观察对象和数值、区间或坐标，能够区分序列匹配、脱靶、递送、剂量和时机等解释？
5. 在没有精确序列时，系统是否应输出“待恢复的具体信息及检索路径”，而不是直接生成泛化的 construct 方向？
6. `research_assessment` 的 `eligible` 是否代表“结构准入”，还是代表“已有足够证据支持方向”？这两个含义是否应在输出中明确区分？

## 七、参考文件与代码位置

- 上一次证据图：`docs/paper_evaluation/ai_reader_deepseek_v4_repeat_20260909/paper_02_graph.json`
- 上一次内部结果：`docs/paper_evaluation/ai_reader_deepseek_v4_repeat_20260909/paper_02_internal.json`
- 确定性 agent 实现：`backend/services/research_agents/agents.py`
- 模型 agent 实现：`backend/services/research_agents/model_agents.py`
- 运行链路与反馈：`backend/services/research_agents/service.py`
- 工具适配器：`backend/services/research_agents/tools.py`
- 语义准入：`backend/services/research_agents/semantics.py`
- 固定规则包：`backend/config/ai_reader_research_rules.json`
- 论文 DOI：`10.3390/ijms23063267`

## 八、记录结论

可以确认的事实是：上一次测试在仅有两条、且序列未报告的 Evidence Unit 上生成了一个 construct 类探索方向，并通过了当前 `research_assessment` 的 `eligible` 检查。

不能从这次运行直接确认的是：为什么没有出现具体靶区、脱靶命中或更高效匹配区。这需要沿着第五节列出的竞争解释检查实际请求、上下文和工具结果。本文档保留这一疑问，不预先替它指定根因。
