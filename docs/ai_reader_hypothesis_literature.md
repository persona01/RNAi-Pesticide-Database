# AI Reader 假设挖掘：文献依据（附属、非规范）

> **引用限制（2026-09-07）**：本文件服务于一份已被否决整体设计的草案。后续工作可独立核验后选择性采用其中的文献条目或局部证据边界，但不得据此接受主文档的整体架构。引用本文件时必须注明“仅引用经独立核验的文献/局部证据，不采纳所附架构整体”，并给出具体条目及原始文献链接。

检索日期：2026-09-05；复核声明：2026-09-07。配套[架构主文](D:/Profession/RNAi_Database/project/quasar-main/docs/ai_reader_hypothesis_architecture.md)，但主文档整体方案已否决。

本次检索围绕三个问题：多智能体如何产生与审查科学假设；图表怎样转成可追踪实验事实；昆虫 RNAi 设计为何必须区分机制与实验情境。纳入 17 篇核心原始研究，另记录定向引用扩展。不是穷尽性系统综述，也不是某种农药配方的验证报告。

以下“访问层级”描述本次实际取得或核读的内容，不把摘要访问写成全文阅读。论文支持的发现与项目采用的架构设计分开陈述。

## 1. 多智能体与图表方法

### A1. Co-Scientist：生成、批判与修订

Gottweis, J., Weng, W.-H., Daryin, A. et al. **Accelerating scientific discovery with Co-Scientist.** *Nature* 655, 487–496 (2026). [DOI: 10.1038/s41586-026-10644-y](https://doi.org/10.1038/s41586-026-10644-y)。

状态：正式同行评审论文，2026-05-19 在线发表；不再仅引用其 2025 年预印本。访问：出版社全文与 Methods。

论文依据：角色分别承担生成、反思、排序和演化；外部检索参与评议，候选经历迭代。其自动相对排名不构成独立实验真值。

架构映射：D/E 提出候选，F 独立找反证，按明确缺口有限修订。边界：论文中的生物医药实验不能证明昆虫防控效力；本项目的六角色及两轮上限是实现选择。

### A2. Virtual Lab：专业协作与研究者反馈

Swanson, K., Wu, W., Bulaong, N. L., Pak, J. E. & Zou, J. **The Virtual Lab of AI agents designs new SARS-CoV-2 nanobodies.** *Nature* 646, 716–723 (2025). [DOI: 10.1038/s41586-025-09442-9](https://doi.org/10.1038/s41586-025-09442-9)。

状态：正式同行评审论文。访问：出版社摘要、图题和参考文献；本次未取得全文。

论文依据：科研协调角色组织专业 Agent，结合专业工具、人类高层反馈及后续实验。

架构映射：按科研职责而非工具数量划分 Agent，研究者决定目标与候选。边界：不据当前访问内容复述细致会议参数；抗体设计工具不能直接移植为 RNAi 效力预测器。

### A3. SciAgents：有来源的关系连接

Ghafarollahi, A. & Buehler, M. J. **SciAgents: Automating Scientific Discovery Through Bioinspired Multi-Agent Intelligent Graph Reasoning.** *Advanced Materials* 37, 2413523 (2025). [DOI: 10.1002/adma.202413523](https://doi.org/10.1002/adma.202413523)。

状态：正式同行评审论文；online 日期为 2024-12-18，卷期年为 2025。访问：出版社全文。

论文依据：知识关系连接与生成、扩展、批评角色结合，支持跨概念提出研究方向。

架构映射：本次任务内组织“物种、基因、处理、结果、来源”关系。边界：概念相邻不是因果证据；无需据此先建全库图数据库。

### A4. ScienceAgentBench：任务级评价

Chen, Z., Chen, S., Ning, Y. et al. **ScienceAgentBench: Toward Rigorous Assessment of Language Agents for Data-Driven Scientific Discovery.** ICLR (2025). [正式会议论文](https://proceedings.iclr.cc/paper_files/paper/2025/file/f12b4df26344f3be803c06b555252efe-Paper-Conference.pdf)；[预印本记录](https://arxiv.org/abs/2410.05080)。

状态：已同行评审，采用正式会议版本。访问：正式会议全文 PDF。

论文依据：将科学数据工作流拆为可独立检查的任务，评价输出和执行结果，并关注成本。

架构映射：分别测试读图、检索、实验可比性与假设质量。边界：该基准主要测科学代码任务，不直接测农药设计、假设新颖性或真实增效。

### A5. ChartQA：视觉与逻辑分别检验

Masry, A., Long, D. X., Tan, J. Q., Joty, S. & Hoque, E. **ChartQA: A Benchmark for Question Answering about Charts with Visual and Logical Reasoning.** *Findings of ACL*, 2263–2279 (2022). [论文及 DOI: 10.18653/v1/2022.findings-acl.177](https://aclanthology.org/2022.findings-acl.177/)。

状态：已同行评审。访问：ACL 元数据与全文 PDF。

论文依据：图表回答需要结合视觉信息与数据、算术或组合推理。

架构映射：将轴/图例/组别识别与后续科学解释分开评价。边界：其主要柱、线、饼图任务不覆盖 RNAi 论文的全部多面板、共定位、误差棒与统计语义。

### A6. DePlot：感知与推理解耦

Liu, F., Eisenschlos, J., Piccinno, F. et al. **DePlot: One-shot visual language reasoning by plot-to-table translation.** *Findings of ACL*, 10381–10399 (2023). [论文及 DOI: 10.18653/v1/2023.findings-acl.660](https://aclanthology.org/2023.findings-acl.660/)。

状态：已同行评审，采用 2023 年正式会议版本。访问：ACL 元数据与全文 PDF。

论文依据：先把图表转为结构化数据表示，再交给语言模型推理。

架构映射：A 输出可核对的观测对象，不只输出散文总结。边界：提取有误差，估读不能伪装成原始数据；不是所有生物图像都适合转为数值表。

### A7. OpenScholar：缺口驱动的再检索

Asai, A., He, J., Shao, R. et al. **Synthesizing scientific literature with retrieval-augmented language models.** *Nature* 650, 857–863 (2026). [DOI: 10.1038/s41586-025-10072-4](https://doi.org/10.1038/s41586-025-10072-4)。

状态：正式同行评审论文，2026-02-04 在线发表；DOI 中的 2025 不是发表年。访问：出版社全文与 Methods。

论文依据：检索证据后生成，自反馈识别缺口，补充检索并带引证修订。

架构映射：C 保存段落级证据，F 的具体疑问触发补证。边界：自反馈不等于独立反驳，检索综合仍可能漏文献或包含不受支持内容。

### A8. SIMPLOT：不能丢弃原图

Kim, W., Park, S., In, Y., Han, S. & Park, C. **SIMPLOT: Enhancing Chart Question Answering by Distilling Essentials.** *Findings of NAACL*, 573–593 (2025). [论文及 DOI: 10.18653/v1/2025.findings-naacl.35](https://aclanthology.org/2025.findings-naacl.35/)。

状态：已同行评审。访问：ACL 元数据与全文 PDF。

论文依据：仅依赖表格可能丢失颜色、位置等信息，图像与结构化信息联合使用具有价值。

架构映射：`FigureEvidence` 同时保留 crop、panel、legend 和观测，后续 Agent 可以回看原图。边界：不是本项目视觉模型已具可靠读图能力的证明。

## 2. 昆虫 RNAi 的科学约束

### B1. 从 RNAi 活性到农业终点

Baum, J. A., Bogaert, T., Clinton, W. et al. **Control of coleopteran insect pests through RNA interference.** *Nature Biotechnology* (2007). [DOI: 10.1038/nbt1359](https://www.nature.com/articles/nbt1359)。

访问：摘要及图标题。论文依据：口服 RNAi 与生长、死亡及植株保护等结果联系起来。情境：主要为西方玉米根虫等鞘翅目，包含人工饲料及生长室植株实验。

架构要求：分别存储分子、个体、作物保护终点；基因沉默不自动等于田间防效。

### B2. 物种选择性与递送情境

Whyard, S., Singh, A. D. & Wong, S. **Ingested double-stranded RNAs can act as species-specific insecticides.** *Insect Biochemistry and Molecular Biology* (2009). [DOI: 10.1016/j.ibmb.2009.09.007](https://doi.org/10.1016/j.ibmb.2009.09.007)；[PubMed](https://pubmed.ncbi.nlm.nih.gov/19815067/)。

访问：摘要。论文依据：实验涉及序列特异性与递送依赖，不同实验昆虫的递送条件不同。情境包括果蝇、赤拟谷盗、豌豆蚜及烟草天蛾的实验饲喂。

架构要求：选择性与递送方式共同记录；不由“RNAi”类别推断非靶标安全。未取得详细证据时，不固定通用序列阈值。

### B3. 剂量、时间与效应层级

Bolognesi, R., Ramaseshadri, P., Anderson, J. et al. **Characterizing the Mechanism of Action of Double-Stranded RNA Activity against Western Corn Rootworm (Diabrotica virgifera virgifera LeConte).** *PLOS ONE* (2012). [DOI: 10.1371/journal.pone.0047534](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0047534)。

访问：全文。论文依据：暴露浓度和持续时间影响结果；mRNA、蛋白及表型变化处于不同时间层次。情境：玉米根虫及论文所研究的构建体。

架构要求：剂量分母、暴露时间、观察时间、终点层级分别存储；不同时间的裸死亡率不能直接比较优劣。

### B4. 降解与胞内加工是不同瓶颈

Shukla, J. N., Kalsi, M., Sethi, A. et al. **Reduced stability and intracellular transport of dsRNA contribute to poor RNAi response in lepidopteran insects.** *RNA Biology* (2016). [DOI: 10.1080/15476286.2016.1191728](https://doi.org/10.1080/15476286.2016.1191728)；[PubMed](https://pubmed.ncbi.nlm.nih.gov/27245473/)。

访问：摘要；作者机构提供下载入口，但本次未取得全文。论文依据：RNA 稳定性、摄取后运输与加工可形成不同限制。情境：马铃薯甲虫、烟芽夜蛾及相关细胞系。

架构要求：E 保留降解、摄取及胞内加工等竞争解释；不能把论文标题概括为整个昆虫目的绝对规律。

### B5. 摄取不等于胞质可用

Yoon, J.-S., Gurusamy, D. & Palli, S. R. **Accumulation of dsRNA in endosomes contributes to inefficient RNA interference in the fall armyworm, Spodoptera frugiperda.** *Insect Biochemistry and Molecular Biology* (2017). [DOI: 10.1016/j.ibmb.2017.09.011](https://doi.org/10.1016/j.ibmb.2017.09.011)；[出版社页面](https://www.sciencedirect.com/science/article/pii/S0965174817301455)。

访问：出版社索引中的摘要与引言内容。论文依据：内体滞留可解释摄取后 RNAi 仍弱的情形。情境：草地贪夜蛾 Sf9 细胞及中肠/脂肪体相关实验。

架构要求：细胞内荧光、定位证据和功能性沉默分开；没有适当定位证据不能宣布成功胞质递送。

### B6. 同一论文也会跨实验物种

Christiaens, O., Tardajos, M. G., Martinez Reyna, Z. L., Dash, M., Dubruel, P. & Smagghe, G. **Increased RNAi Efficacy in Spodoptera exigua via the Formulation of dsRNA With Guanylated Polymers.** *Frontiers in Physiology* (2018). [DOI: 10.3389/fphys.2018.00316](https://www.frontiersin.org/journals/physiology/articles/10.3389/fphys.2018.00316/full)。

访问：全文。论文依据：保护、摄取及活体结果提供不同层次的证据。活体生物测定为甜菜夜蛾，摄取图使用来自 Choristoneura fumiferana 的 CF203 中肠细胞。

架构要求：按 panel 绑定物种/细胞系；不把离体稳定性或另一物种细胞的摄取直接等同当前昆虫体内增效。这是面板归属测试的具体候选样例。

### B7. 换靶标未必绕过抗性

Khajuria, C., Ivashuta, S., Wiggins, E. et al. **Development and characterization of the first dsRNA-resistant insect population from western corn rootworm, Diabrotica virgifera virgifera LeConte.** *PLOS ONE* (2018). [DOI: 10.1371/journal.pone.0197059](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0197059)。

访问：全文。论文依据：降低摄取与多个 dsRNA 的交叉抗性相关。情境：由田间筛选及实验室选择建立的西方玉米根虫群体。

架构要求：记录种群与抗性背景；“更换基因”需验证是否改变真正瓶颈。不能概括为所有野外种群已经存在同样抗性。

### B8. 胞内跨膜转运的机制证据

Tanaka, T., Yano, T., Usuki, S. et al. **Endocytosed dsRNAs induce lysosomal membrane permeabilization that allows cytosolic dsRNA translocation for Drosophila RNAi responses.** *Nature Communications* (2024). [DOI: 10.1038/s41467-024-51343-4](https://www.nature.com/articles/s41467-024-51343-4)；[PubMed](https://pubmed.ncbi.nlm.nih.gov/39143098/)。

访问：开放全文页面；本次核读摘要、引言和 PubMed 图说明。论文依据：摄取后的跨膜转运可作为独立机制研究。情境：果蝇 S2 细胞及果蝇遗传模型。

架构要求：连接定位、机制与功能证据；该机制可启发假设，不能直接推广成其他害虫的制剂结论。

### B9. 组织依赖的摄取

Shi, X., Liu, Y., Liu, X. et al. **Cellular uptake of extracellular dsRNA is tissue-dependent in insects.** *BMC Biology* 24, 60 (2026). [DOI: 10.1186/s12915-026-02526-6](https://link.springer.com/article/10.1186/s12915-026-02526-6)。

访问：全文。论文依据：摄取效率及机制依赖组织。情境：主要为迁飞蝗，多项实验基于体腔注射；赤拟谷盗与亚洲玉米螟用于部分跨物种验证。

架构要求：组织、龄期和途径是证据适用范围的一部分；注射后组织可达性不能换算为口服可达性。

以上 B1–B9 均为正式期刊原始研究。访问范围不同，因此架构仅采用对应证据层级支持的原则，不据摘要补出具体效应量、参数或配方。

## 3. 关键主张与证据边界

| 架构主张 | 来源指针 | 证据层级 | 不支持的外推 | 下一步检查 |
|---|---|---|---|---|
| 生成与独立评议应分工 | A1 正文/Methods；A2 摘要与图题 | 方法依据；具体角色安排为本项目分析 | 六 Agent 必然优于单 Agent | 同资料、同预算消融 |
| 图表结构化后仍需保留原图 | A6 方法；A8 正文 | 图表方法依据 | 所有生物图均可可靠表格化 | RNAi 面板级标注评价 |
| 同篇论文不等于同实验对象 | B6 图与正文 | 直接实验情境证据 | 论文主物种可填入全部面板 | 用跨物种面板检测归属错误 |
| 沉默、死亡和植株保护不能直接混排 | B3 正文；B1 摘要/图题 | 机制与终点证据 | 沉默率越高防效必越高 | 对齐时点、对照与最终终点 |
| 摄取和胞质可用性必须分开 | B5 摘要/引言；B8 摘要/图说明 | 情境限定的机制证据 | 荧光入胞即可说明有效递送 | 回看定位与功能实验 |
| 设计迁移要限定组织、途径、种群 | B9 正文；B7 正文 | 情境限定的直接实验 | 注射结果代表口服；换靶标一定绕过抗性 | 建可比组和竞争假设 |
| “优先验证”不同于“已证实最优” | A1 的自动排名边界；上述 B 类情境差异 | 文献依据与本项目分析 | Agent 评分是效力或成功概率 | 独立前瞻实验 |

本架构不依赖“多 Agent 讨论自然产生真理”。其可检验价值来自不同角色是否取得了遗漏证据、纠正了错误归属、避免了不当比较，并提出了更能区分机制的研究问题。

## 4. 引用扩展与检索记录

### 4.1 前后向扩展

| 种子 | 实际后向检查 | 实际前向检查 | 对架构的影响 |
|---|---|---|---|
| Co-Scientist | 参考文献 35 指向 Khan 等 ICML 2024 辩论研究 | DeepEvidence 2026 出版页面的参考文献 14 引用 Co-Scientist | 辩论需要可追踪依据；可做缺口驱动的广度/深度检索，但不据此认定多 Agent 普遍占优 |
| DePlot | 原文与参考文献引用 ChartQA | SIMPLOT 全文讨论并引用 DePlot | 保留视觉输入，避免只传表格 |
| Bolognesi 2012 | 参考文献 7、8、9 指向 Baum 2007、Whyard 2009、Mao 2007 | 后续 Christiaens 2018 及 Bachman 2013 的正文/引文承接相关研究 | 强化剂量、时间与序列情境字段；Mao 不列入本次核心证据 |
| Shukla 2016 | 作为机制种子，未完成其全部后向网络 | Yoon 2017 引言承接其摄取后加工问题 | 增加内体滞留这一竞争解释 |

扩展条目的原始来源：

- Khan, A. et al. **Debating with More Persuasive LLMs Leads to More Truthful Answers.** ICML, PMLR 235, 23662–23733 (2024)。本次访问摘要与会议元数据。[正式论文页](https://proceedings.mlr.press/v235/khan24a.html)。
- Wang, Z., Chen, Z., Yang, Z. et al. **Empowering biomedical evidence exploration and synthesis with deep knowledge graph research.** *Nature Machine Intelligence* 8, 1142–1156 (2026)。本次访问摘要、参考文献片段与出版元数据。[DOI: 10.1038/s42256-026-01266-0](https://doi.org/10.1038/s42256-026-01266-0)。
- Bachman 2013 的相关研究存在[2013 年勘误记录](https://link.springer.com/article/10.1007/s11248-013-9744-1)。本次未取得更正正文，因此不把该研究的具体序列阈值写成系统规则。

这是定向引用扩展，不是完整 cited-by 网络或独立他引计数。

### 4.2 实际查询

查询按主题归并，日期均为 2026-09-05；结果优先采用出版社、正式会议、PubMed 与作者原稿。

| 目的 | 查询或访问动作 | 处理 |
|---|---|---|
| 科研团队方法 | `site.arxiv.org Towards an AI co-scientist 2025 Gottweis`；`site.nature.com Virtual Lab AI agents design new SARS-CoV-2 nanobodies Swanson 2025`；`site.arxiv.org SciAgents automating scientific discovery multi-agent 2024` | 查到原始研究，进一步定位正式出版版本 |
| 版本状态 | `SciAgents automating scientific discovery multi-agent intelligent graph reasoning Advanced Materials 2025 DOI`；`"ScienceAgentBench" site:proceedings.iclr.cc/virtual/2025` | 区分预印本、online 日期与卷期年 |
| 科学任务评价 | `site.arxiv.org ScienceAgentBench Toward Rigorous Assessment Language Agents Data-Driven Scientific Discovery 2024` | 使用 ICLR 正式全文，未把代码任务评价当假设效力评价 |
| 图表方法 | `site.aclanthology.org DePlot One-shot visual language reasoning plot-to-table translation 2023`；`site.aclanthology.org ChartQA benchmark question answering charts visual logical reasoning 2022` | 纳入 A5/A6；继续前向检查 SIMPLOT |
| 文献综合 | `PaperQA2 Language agents achieve superhuman synthesis scientific knowledge Nature 2025 2026 published` | 找到相关工作后选择 OpenScholar 正式论文；没有擅自把 PaperQA2 标为已同行评审 |
| Co-Scientist 引用扩展 | `"Debating with More Persuasive LLMs Leads to More Truthful Answers" site:proceedings.mlr.press`；`"Accelerating scientific discovery with Co-Scientist" "references" -site:reddit.com -site:researchgate.net` | 定位 Khan 与 DeepEvidence；核对引用关系 |
| DePlot 引用扩展 | `"DePlot" "ChartInstruct" site.aclanthology.org`；`"DePlot" "SIMPLOT" "aclanthology.org/2025"` | 阅读 SIMPLOT 原文并定位 DePlot |
| RNAi 奠基与特异性 | `Baum 2007 Control coleopteran insect pests RNA interference nature biotechnology DOI`；`Whyard Singh Wong 2009 Ingested double stranded RNAs act species specific insecticides DOI` | 纳入 B1/B2；限定摘要可支持的结论 |
| 稳定性和载体 | `Shukla 2016 reduced stability intracellular transport dsRNA RNAi efficiency insects DOI`；`Christiaens 2018 increased RNAi efficacy Spodoptera exigua dsRNA delivery polymers DOI` | 纳入 B4/B6，区分机制及实验对象 |
| 时间和抗性 | `Bolognesi 2012 Characterizing mechanism action double stranded RNA western corn rootworm dose time DOI`；`Khajuria 2018 Development characterization first dsRNA resistant insect population western corn rootworm DOI` | 纳入 B3/B7，形成条件比较要求 |
| 内体转运 | `Yoon Gurusamy Palli 2017 Accumulation dsRNA endosomes contributes inefficient RNA interference fall armyworm DOI` | 纳入 B5；用出版社与 Crossref 的对应 DOI 记录核对元数据 |
| 近期原始研究 | `RNAi insect 2024 2025 dsRNA field resistance original research endocytosis uptake`；`"Cellular uptake of extracellular dsRNA is tissue-dependent in insects" DOI authors`；`"Endocytosed dsRNAs induce" "2024" "authors"` | 补充 B8/B9，记录细胞、物种与组织边界 |

访问限制：Virtual Lab 的全文回退未成功；Shukla 的作者存储页下载未成功；部分出版社仅得到摘要或引言索引。ScienceAgentBench 的 OpenReview 访问问题由正式 proceedings PDF 替代。无关搜索命中和错误页面未进入核心证据集。

选择原则：保留能改变 Agent 职责、数据字段、比较方法或评价设计的原始研究；不以评论文章、产品宣传、检索摘要拼接或未经读取的具体数字支撑架构。对于证据范围内仍未回答的问题，交由实际论文分析、数据库质量检查与后续实验解决。
