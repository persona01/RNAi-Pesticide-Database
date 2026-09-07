# AI Reader V4 随机文献测试报告（paper 07）

## 结论

当前 V4 链路在本篇文献上的确定性评估结果为：

| 指标 | 结果 |
|---|---:|
| 原始 Gold 事实 | 56 |
| V4 标准排除 | 5 |
| 实际计分 Gold | 51 |
| TP | 45 |
| FP | 3 |
| FN | 6 |
| Precision | 93.8% |
| Recall | 88.2% |
| F1 | 90.9% |
| 不合格上下文 | 0 |
| 严格 owner 错绑 | 1 |

这次结果说明：此前针对多靶点和处理所有者的修复有效，主要处理组、组合靶基因、
剂量方案和阴性结果均能保留；但链路仍存在跨物种字段传播、结果窗口丢失方法时序，
以及递送优化结果漏提取的问题。

本结果是 V4 标准下的确定性评估，没有进行独立 GPT 评审。

## 测试对象与冻结

- 论文：*Assessing nanoparticle-enabled dsRNA delivery for oral RNAi in two
  orthopteran pests: Schistocerca gregaria and Melanoplus sanguinipes*
- DOI：`10.1016/j.jinsphys.2025.104825`
- 文件：`test/AI_reader_test/7.pdf`
- PDF SHA-256：`cb3ab49d91c3f6e3670b944f72c4ef34a809b5306532e4d97191464c31ef0319`
- 模型：`deepseek-v4-flash`
- Pipeline：`ai-reader-pipeline-v4`
- Prompt：`ai-reader-v4.0.0`
- 正式运行耗时：283.11 秒
- 公开记录：42 条
- eligibility：42 条接受、0 条拒绝、0 条 uncertain

随机选择范围为 paper 02、05、07、09、10。使用 32 字节系统随机熵，
按无符号 32 位小端整数对 5 取模，选中 paper 07。论文、V4 标准、运行代码、
Gold 事实和评估边界均在正式计分运行前冻结。

## FP：不支持或错误的预测

### FP01：把 M. sanguinipes 的 400 bp 长度传播到 S. gregaria

- 预测：`S. gregaria / GAPDH / RNA Length = 400`
- 论文：400 bp 只在表 1 中对应 M. sanguinipes 的 dsGAPDH 扩增子。
- 判断：论文没有报告 S. gregaria dsGAPDH 的长度。
- 计数：同一错误重复出现在多个 S. gregaria 处理记录中，只按一个
  “跨物种长度传播”语义事实计 1 个 FP。
- 链路位置：首个提取窗口已产生错误；owner gate 只验证目标/测量基因，
  没有验证长度字段是否与物种和序列 owner 共同绑定。

### FP02：给 M. sanguinipes 注射剂量实验补出了 72 h

- 预测：四个注射剂量均写为 `72 h after injection`。
- 论文：明确给出 50、100、500、1000 ng 和 5 µL 注射体积，但本篇正文
  没有明确给出该剂量反应实验的取样时间。
- 判断：这是无来源的实验级时间补全。
- 计数：四个剂量行属于同一个剂量反应实验，因此只计 1 个 FP。
- 链路位置：该候选的 owner quote 为 `unverified`，现有 soft gate 仍将完整
  记录保留；它没有做到字段级证据约束。

### FP03：把相隔 24 h 的连续注射写成 co-injection

- 预测：`Co-injection of dsRNase2 and dsGAPDH`。
- 论文：先注射 10 µg dsdsRNase2，24 h 后再注射 25 µg dsGAPDH。
- 判断：靶基因组合正确，但处理时序错误。
- 计数：GAPDH 与 dsRNase2 两个终点记录使用相同错误措辞，只计 1 个
  “同步注射”事实。
- 链路位置：结果窗口只看到 knockdown 段落，生成了缺少方法上下文的稀疏重复
  记录；后续没有用首个窗口中的正确时序解决冲突。

## FN：遗漏的 V4 核心事实

### FN01：dsRNase2 的功能

论文明确把 dsRNase2 描述为中肠中的 dsRNA 降解核酸酶。输出保留了靶基因，
但没有保留其“降解 dsRNA”的作用。

### FN02：S. gregaria 口服组合组的 GAPDH 反向升高

输出保留了“口服未造成 knockdown”，但漏掉了
`dsRNase2_GAPDH` 口服组头部 GAPDH 表达显著升高。该事实会改变用户对结果的
理解，不能由“无显著降低”完全替代。

### FN03：M. sanguinipes 的 PLGA-dsCHS1 处理

图 3B 明确包含 PLGA-dsCHS1，输出只建立了该物种的 PLGA-dsGAPDH 条目，
漏掉 CHS1 处理 owner。

### FN04：PLGA-dsCHS1 未造成显著 knockdown

由于 CHS1 处理条目缺失，相应的阴性分子结果也未进入输出。处理身份和处理结果
是两个独立核心事实，因此分别计 FN03 和 FN04。

### FN05：PLA-PEG 延长 dsRNA 稳定性

论文报告裸 dsRNA 在 S. gregaria 中肠液中 0.5 h 内完全降解，而
PLA-PEG-dsRNA 可检测至 2 h。该递送优化结果没有进入公开输出。

### FN06：PLA-PEG-dsRNA 的脂肪体摄取

论文报告口服 24 h 后两种害虫脂肪体均检测到 Cy3-PLA-PEG-dsRNA 信号，
且 S. gregaria 更强。该摄取结果没有进入公开输出。

## 未计入 FP/FN 的诊断

- S. gregaria 记录被写入 M. sanguinipes 的 accession `PQ638923`。
  这是实际的跨物种传播，但 `Accession` 已被 V4 从 headline 评分中排除，
  因此只记录诊断，不计 FP。
- `GAPDH`、`CHS1`、`Sec23`、`AChE` 的展开名称没有作为额外 Gene Function
  FN。论文只给出靶基因全名，没有另行陈述有用的功能说明；强制重复会使标准过严。
- PLA-PEG:dsRNA 的 `10:1` 制备比例作为可选制剂细节排除。公开结果已正确保留
  PLA-PEG 载体身份。
- M. sanguinipes 的 `dsRNase2+GAPDH` PLGA 组合在方法中由 “both species”
  支持，但图 3B 未单列该组，按歧义诊断保留，不计 FP。
- 42 条公开记录中存在多个支持性重复和低特异性摘要。V4 不因重复或行拆分本身
  扣分。

## 链路判断

### 已改善

1. 不同靶基因组合没有被压成单基因条目。
2. 裸 dsRNA、PLGA、PLA-PEG，以及短期/长期处理大体保持了各自 owner。
3. M. sanguinipes 的四个 PLA-PEG 靶基因和 GAPDH/Sec23 长期方案均正确拆分。
4. eligibility gate 没有过度拒绝：42 个候选全部保留，0 个因严格规则丢失。

### 仍需修复

1. **字段级 owner 约束不足。**  
   当前 owner gate 能检查靶基因与测量基因，却不能阻止 RNA Length、
   Accession、Duration 从邻近物种或实验传播。

2. **跨窗口冲突没有整合。**  
   方法窗口保留了“相隔 24 h 的连续处理”，结果窗口却生成
   `co-injection`；两者同时进入公开结果，没有发生时序冲突消解。

3. **优化结果没有稳定映射到 RNA 条目。**  
   第二窗口覆盖了稳定性和摄取段落，但模型更偏向创建具有明确靶基因的
   knockdown 条目，导致稳定性和 uptake 两类 RNA 递送证据完全漏出。

4. **soft gate 偏宽松而不是偏严格。**  
   `owner_quote_unverified` 只产生 review flag，不会阻止无证据的 Duration。
   因此本次没有发现“类似 AI assistant 的过严 gate”；实际风险是对单个字段
   缺乏证据约束。

## 总体评价

本篇测试不是 `FP=0/FN=0`，因此没有出现“通过针对单篇规则把错误全部消掉”的
表面过拟合。F1 90.9% 表明主干提取质量较好，但仍有三类具有泛化意义的缺陷：

- 跨物种字段传播；
- 结果摘要覆盖方法时序；
- 非 knockdown 的递送优化证据漏提取。

这三个问题都应在链路层修复，而不应通过继续放宽 V4 标准来消除。

## 限制

- 仅测试一篇冻结文献；
- 仅运行一次，不能证明运行间稳定性；
- 未进行独立 GPT 评审；
- 本结果不能单独证明多论文泛化能力。
