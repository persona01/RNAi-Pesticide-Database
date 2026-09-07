# 文字版图表与表格生成规划

本文件只规定图表内容和数据绑定，不生成图片、SVG、PDF、TIFF或投稿版表格。制图前不得重新选择数据口径。

## Figure 1：数据库数据结构与整理流程（建议人工制作）

- 核心结论：五类RNAi策略数据经统一字段层和质量统计形成7477条可检索记录。
- 面板A：文献证据到五类表的整理流程；节点依次为论文证据、实验单元、HIGS/MIGS/Others/SIGS/VIGS、公共字段、类别特异字段、冻结快照。
- 面板B：五表公共字段与特异字段结构；公共字段取 `analysis_rows.csv` 的14列，特异字段直接取五张快照CSV表头。
- 面板C：数据质量控制规则，注明 `N/A`计缺失、原始值与规范化值分离、复合实验不得跨条件绑定。
- 数据源：`freeze_manifest.json`、`database_snapshot/*.csv`、`field_completeness.csv`。
- 标注：总数7477及五类n；不要在流程图中使用旧稿件的4819基因或未经本次冻结确认的数字。
- 颜色：HIGS蓝、MIGS橙、Others灰、SIGS绿、VIGS紫；公共字段用中性深灰。
- Caption要点：说明这是数据库构建与冻结数据流，不是PRISMA检索筛选流程。

## Figure 2：平台架构、操作流程与序列搜索（建议人工制作）

- 核心结论：平台将结构化数据库检索、AI Reader、AI Assistant和局部序列相似性检索集成在同一工作流。
- 面板A：浏览器界面—API—PostgreSQL—Reader/Assistant服务的架构图。
- 面板B：用户操作流程：实体查询、字段证据、聚合/比较、论文读取、证据回溯。
- 面板C：序列搜索界面截图或人工界面复刻；明确标注 Smith–Waterman local sequence similarity search。
- 参数标注：match 2、mismatch −0.5、gap-open −2、gap-extend −1。
- 数据源：`database_summary.json` 的 `sequence_search`；界面素材需人工从冻结版本截图。
- 颜色：数据库路径深蓝、LLM路径紫、证据返回绿色、用户交互灰黑。
- Caption要点：序列相似性不是全局比对，也不等同于数据库文本搜索。

## Figure 3：数据库构成与数据完整度（后续可选脚本绘制）

- 核心结论：Others占主体；长度与GC缺失较多，而效率类别覆盖较高。
- 面板A：五类记录数量横向条形图，按数量降序：4974、1648、369、359、127；横轴记录数，条末标n与占比。
- 面板B：RNA Length、GC Content、Knockdown Efficiency、RNAi Efficiency on Phenotype的100%堆叠条形图，分valid/missing/noncanonical。
- 面板C（可选）：Pest Order、Gene Type及效率分布；必须直接从五张冻结表重算，并在图下注明缺失量与多值拆分规则。
- 数据源：`database_summary.json`、`analysis_field_status.csv`、`database_snapshot/*.csv`。
- 排序：类别按记录数降序；字段按正文出现顺序；分类值按频次降序，N/A单独置末。
- 颜色：有效深绿、缺失浅灰、非规范橙；五类别沿用Figure 1颜色。
- Caption要点：所有分母均为7477；多值字段的assignment数不得误写为record数。

## Figure 4：AI Reader流程、证据案例与定量结果（流程和案例建议人工制作）

- 核心结论：V4在冻结paper-01的31个launch-core语义事实中匹配29个，漏掉Cy3标记RNA剂量和两阶段生物暴露时间链；单篇结果不能证明泛化。
- 面板A：V4确定性流程：原论文Gold → 冻结公共结果 → 语义等价、跨字段匹配和非惩罚诊断 → TP/FP/FN。
- 面板B：展示naked dsRNA如何在Notes中满足formulation-status事实，以及为什么bare dsRNA不应强制写入Delivery Material。
- 面板C：V4 paper-01的TP 29、FP 0、FN 2与三项语义override。
- 面板D：七项链路诊断，区分旧标准误判、非惩罚字段质量提示和两个计分的真实链路遗漏。
- 数据源：`../ai_reader_deepseek_v4/benchmark_v4/EVALUATION.json`、`REPORT.md`、`CHAIN_DIAGNOSIS_PAPER_01.md`。
- 样本量：1篇、31个launch-core Gold事实；必须明确不代表多论文泛化。
- 颜色：TP绿、FP橙红、FN蓝灰、uncertain浅灰；四实体使用同色不同明度以避免暗示策略优劣。
- Caption要点：precision 1.000、recall 0.935、F1 0.967；无独立GPT判卷；仅一篇冻结论文。

## Figure 5：AI Assistant工作流、两系统比较与简单多任务（流程和trace建议人工制作）

- 核心结论：数据库工具提高真实用户数据库问答成功率，但实体规范化、单字段检索和跨表比较仍是主要瓶颈；无工具模型主要完成概念部分。
- 面板A：题目 → 路由/规划 → 数据库工具 → 证据 → 回答的V16流程；旁路绘制同模型无工具对照。
- 面板B：八题型真实用户平均得分与成功率分组点图，V16与no-tool并列；数据取`assistant_user_accuracy_metrics.csv`的category行。
- 面板C：两系统五档分数分布（0、0.25、0.50、0.75、1.00）堆叠条形图，同时标注成功阈值0.75。
- 面板D：简单多任务逐题得分热图，概念子任务与数据库子任务按`real_user_review_final.json`的理由人工编码后展示。
- 面板E：用户可理解的澄清/拒答案例，区分正确澄清、泛化拒答和错误执行，不展示内部合同术语命中率。
- 面板F：人工选择一条代表性trace，显示问题、工具证据、引用和最终判断；不得选择事后改写问题。
- 数据源：`ai_assistant/assistant_user_accuracy_metrics.csv/json`、`real_user_review_final.json`、`review_packets_final/cases/*/system_outputs.json`。
- 样本量：总n=50；八类n依次5/5/10/8/7/5/5/5；所有比率同时标明成功题数与题目总数。
- 颜色：V16深蓝、no-tool浅灰；正确绿、错误橙、遗漏红、路由紫。两系统颜色在所有面板固定。
- Caption要点：答案采用五档用户可用性rubric；得分≥0.75定义为成功；未明确要求全部时不以数据库全量记录作为输出要求。

## Table 1：数据库快照与完整度（仅规划，不排版）

- 行：五类记录数、总记录、害虫/目/基因/参考文献/DOI去重数、四个分析字段的valid/missing/noncanonical。
- 列：metric、value、numerator、denominator、definition、source。
- 唯一数据源：`standardized_results.csv` 的database行及 `field_completeness.csv`。
- 脚注：原始值去重、N/A缺失口径、多值字段规则、冻结版本/日期/PostgreSQL版本。

## Table 2：Reader与Assistant正式评测（仅规划，不排版）

- Reader区：V4语义precision/recall/F1、TP/FP/FN、语义override数、非惩罚诊断数及样本限制。
- Assistant区：两系统总体与八题型平均用户得分、成功率、满分率、部分可用率及五档分数分布。
- 数据源：`../ai_reader_deepseek_v4/benchmark_v4/EVALUATION.json`、`assistant_user_accuracy_metrics.csv`、`standardized_results.csv`。
- 每个比率必须同时显示分子/分母；uncertain数量放脚注且不进入分母。
- 不把dry-run、旧25题13/25、旧20/20或runner流程断言通过率放入正式表。
