# RNAi 数据库 AI 助手 (RAG) 业务术语与字段映射字典

本字典文件用于配置 AI 的基础预设知识（System Prompt），帮助大语言模型（LLM）理解用户的自然语言如何映射到底层数据库表和字段中，从而实现精准的 Text-to-SQL 查询。

---

## 1. 核心业务分类表 (Core Tables)

数据库将不同的 RNAi 诱导方式分为了5 张主表，AI 需要根据用户的提问判断查询哪张表：
| 数据库表名 | 业务术语 (全称) | 定义与识别特征 |
| :--- | :--- | :--- |
| `sigs` | Spray-Induced Gene Silencing (喷洒诱导基因沉默) | 涉及将 dsRNA 或靶向 RNA 溶液直接喷洒、施用于植物表面或环境。关键词：Spray, 喷洒, 表面施用。 |
| `higs` | Host-Induced Gene Silencing (宿主诱导基因沉默) | 将表达靶向 RNA 的转基因构建体导入植物体内，植物作为载体发挥作用。关键词：Host, 宿主, 转基因植物, Transgenic plant。 |
| `migs` | Microbe-Induced Gene Silencing (微生物诱导基因沉默) | 利用工程化微生物（细菌、真菌等）在宿主内表达和递送靶向 RNA。关键词：Microbe, 微生物, 细菌介导, 酵母表达。 |
| `vigs` | Virus-Induced Gene Silencing (病毒诱导基因沉默) | 利用植物或昆虫病毒载体递送靶向 RNA 序列。关键词：Virus, 病毒。 |
| `others` | Others (其他/混合策略介导) | 其他通过注射、直接喂食或未在此前分类的诱导方式。关键词：Injection, 注射, 喂养 (非特定载体介导)。 |

---

## 2. 核心公共字段映射 (Common Fields Mapping)

这些字段在所有 5 张表中基本通用，是回答基础问题的核心指标：

### A. 靶标物种信息 (Target Species Identity)
* `Target Pest` (靶标害虫): 实验针对的具体害虫物种，如 *Helicoverpa armigera* (棉铃虫), *Drosophila melanogaster* (黑腹果蝇)。
* `Pest Order` (害虫分类目): 害虫在分类学中的“目”，如 Lepidoptera (鳞翅目), Coleoptera (鞘翅目), Diptera (双翅目)。
* `Pest Developmental Stage` (害虫发育阶段): 实验施加时害虫处于的生命周期，如 Egg (卵), Larva/Nymph (幼虫), Pupa (蛹), Adult (成虫)。Larva/Nymph分为多个育龄
* `Pest Taxonomy ID` / `Taxonomy ID`: NCBI 物种分类号。

### B. 靶标基因信息 (Target Gene Details)
* `Target Gene` (靶标基因): 被沉默的具体基因名称或缩写，如 *vATPase*, *DS28*。
* `Gene Type` (基因类型): 基因的生物学功能的宏观分类，如 Metabolism (与代谢相关的基因)。
* `Gene Function` (基因功能): 基因的具体生物学功能，如 "governs molting and metamorphosis"。
* `Accession` (基因序列号): GenBank 等数据库的登录号。

### C. RNA 分子与质控指标 (RNA Molecular Attributes)
* `RNA Type` (RNA 类型): 序列的形式，如 dsRNA, siRNA, hairpin RNA。
* `RNA Length` (RNA 长度): 序列长度，单位为 bp。
* `GC Content` (GC 含量): 序列中鸟嘌呤和胞嘧啶占总碱基的百分比。
* `RNA Production Method` (RNA 制备方法): 如 In vitro synthesis (体外合成), In vivo expression (体内表达)。
* `RNA Sequence` / `mRNA Sequence` / `dsRNA Sequence`: 实验使用的核心分子序列。
* `MFE Secondary Structure` (二级结构最低自由能): RNA 结构稳定性的核心指标,这是系综中具有最低自由能的单一结构。
* `Centroid Secondary Structure`: 质心二级结构信息,系综中与其他所有可能结构在碱基配对距离上最接近的那个结构.Centroid 结构包含了系综中最普遍、最常出现的那些碱基对

### D. 实验表型结果与效能 (Efficacy and Phenotypes)
* `Knockdown Efficiency` (基因敲低效率): 靶标基因的敲低效率，以low、medium、high三个分类表示。
* `Relative mRNA Level` (相对 mRNA 表达量): 处理组与对照组的表达比值。
* `Phenotypic Result` (表型结果详述): 实验观察到的具体生物学变化。
* `Phenotype` (表型概括): 给结果进行的宏观归类，如 Lethality (致死), Stunted Growth (发育迟缓)。
* `RNAi Efficiency on Phenotype` (表型效能评价): 表示该 RNAi 对表型的综合干预效果。

### E. 文献溯源属性 (Provenance)
* `Reference` (文献名称/引用): 记录研究的文献参考。
* `DOI`: 数字对象唯一标识符，用户溯源文章的核心链接点。
* `Notes` (特殊说明): 该研究中不可忽视的特殊限制、备注或实验异常。

---

## 3. 各表专属特异性字段 (Specific Delivery & Implementation Fields)

当提问涉及具体的实施手段时，必须引导 AI 根据方法寻找不同表中的特征字段：

### SIGS (喷洒介导) 专属
* `Delivery Material` (递送材料): 如 Nanoclay (纳米粘土), Liposome (脂质体)。
* `Feeding Material` (喂养介质): 被污染或带有 RNA 的目标叶片或人工饲料。
* `Dosage` (剂量): 施加的浓度或数量。
* `LC50` (半数致死浓度): 杀死一半测试个体的浓度，是评估药效的骨干指标。

### HIGS (宿主植物介导) 专属
* `Transgenic Plant` (转基因植物物种): 充当宿主的植物品种，如 *Arabidopsis thaliana* (拟南芥)。
* `Transformation Method` (转化方法): 将基因导入植物的方法，如 *Agrobacterium tumefaciens* (农杆菌介导)。
* `Transgenic Site` (转基因插入位点/部位): 在体内表达的详细位置。
* `Expression System` (表达系统) & `Vector` (载体): 如 35S 启动子或特定质粒构建。

### MIGS (微生物介导) 专属
* `Microbe` (微生物名称) & `Microbe Category` (微生物类型): 如 *Escherichia coli* HT115 (常见大肠杆菌变种)。
* `Yield` (重组表达产量): 微生物工程产出靶向核酸的总量/浓度。
* `Vector` (微生物载体): 用于携带致死组分的工程转化质粒。

### VIGS (病毒介导) 专属
* `Virus` (病毒名称) & `Vector` (病毒载体构建): 如 TRV (烟草脆裂病毒)。

### 共享条件 (Shared Conditions)
* `Application Method` (施用方法): Migs, Vigs, SIGS, Others 中常现的操作方式，如 Root drench (灌根), Spray (喷雾), Injection (注射), Feeding (喂食)。
* `Experimental Environment` (实验环境): 如 Laboratory (实验室), Field (田间), Greenhouse (温室)。
* `Duration` / `Time Post-Application` (观察/干预周期): 评估从操作到起效时间跨度的指标。
