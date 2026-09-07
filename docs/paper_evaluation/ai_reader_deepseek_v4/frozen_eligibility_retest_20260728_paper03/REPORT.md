# AI Reader V4 frozen eligibility 复测报告：paper03

## 1. 测试边界

- 测试日期：2026-07-28
- 论文：Rodrigues et al. (2021), *First Sprayable Double-Stranded
  RNA-Based Biopesticide Product Targets Proteasome Subunit Beta Type-5 in
  Colorado Potato Beetle*
- DOI：10.3389/fpls.2021.728652
- PDF：`test/AI_reader_test/3.pdf`
- PDF SHA-256：
  `4B1021D4881A66B0864832822E51B2C5B0ADCEED6148023330C45BE68AB9CA8D`
- 模型：`deepseek-v4-flash`
- Pipeline：生产 V4 `single_pass`
- Eligibility mode：`frozen`
- 模型重新运行：是
- 独立 GPT judge：否

paper03 是从 paper03、paper04、paper06 中随机抽中的论文；paper01、paper07 和
paper08 因此前已经测试而排除。本次输出写入独立目录，没有覆盖冻结 benchmark。

## 2. 运行结果

| 指标 | 结果 |
|---|---:|
| 状态 | success |
| 总耗时 | 208.222 s |
| extraction windows | 2 |
| extraction schema repair | 0 |
| 远程 eligibility judge 调用 | 0 |
| 原始候选 | 16 |
| `published_without_judge_count` | 16 |
| accepted / rejected / uncertain | 0 / 0 / 0 |
| 唯一 entries | 13 |
| 唯一 evidence variants | 13 |
| 唯一 public projections | 13 |
| quarantined candidates | 0 |
| field rejections | 0 |
| hard / soft / allow gate decisions | 0 / 30 / 16 |

两个窗口各返回 8 个候选。V4 contract 对三个内容与身份均相同的重复候选进行了
稳定去重，因此最终得到 13 个唯一 projection。

## 3. Eligibility 冻结核验

冻结行为符合设计：

1. diagnostics 明确记录 `mode=frozen`；
2. 两个非空 extraction window 均未进入 eligibility judge；
3. 16 个候选按 extraction 顺序进入 V4 contract；
4. 候选没有被伪记为 accepted 或 uncertain；
5. 没有把 dsGFP、未处理组或 spinosad comparator 单独发布成数据库条目；
6. 13 个公开 projection 均属于 Ledprona/dsPSMB5 intended target treatment。

因此，本次样本未发现“冻结 eligibility 导致 control 泄漏”的问题。

## 4. 抽取内容概览

公开结果正确保留了以下核心语义：

- 靶标害虫：*Leptinotarsa decemlineata*；
- 靶基因：PSMB5；
- RNA 类型：dsRNA；
- RNA 长度：490 bp；
- 生产方法：cell-free bioprocessing platform；
- 实验剂量：实验室浓度和温室 `g ai/ha` 梯度；
- 6 h、24 h、72 h 暴露以及 9/14 d 观察结果；
- PSMB5 mRNA/蛋白变化；
- 幼虫死亡率、存活率和温室防效。

论文只报告 490 bp 全长、460 bp 生物活性区和 15 bp ITS flank，没有公开完整
核苷酸序列。因此 `sequence_not_reported` 是正确诊断，不是 FN。

## 5. 原文抽查结果

### 5.1 明确问题

**FN01：二龄幼虫信息被泛化。**

论文的方法、Figure 7、Figure 8 和温室试验均明确以 second-instar CPB larvae
为主要实验对象。公开记录仅保留 `Larva/Nymph`，没有保留 `2nd instar`。根据
V4 对 useful developmental stage 的要求，这是一个确定的细节缺失。

### 5.2 需要复核但暂不计 FP

部分 24 h 和 72 h 暴露记录把论文跨处理组概括的 `72-89%` mRNA decrease 和
`76-88%` protein decrease 放入单个 duration-specific record。论文正文同时讨论
多个暴露组，当前表述可能比原文的 owner/time binding 更具体。

由于原文段落和 Figure 8 的统计口径并不完全相同，本次将其标记为
`ambiguous binding risk`，不在没有预冻结 Gold 的情况下武断计为 unsupported FP。

### 5.3 非 headline 问题

- 13 个 projection 都因缺少公开核苷酸序列而形成 provisional identity；
- 相同 PSMB5 treatment 被拆成多个 entry；
- 11 个唯一 projection 带有 `owner_quote_unverified`。

根据 V4，row over-splitting 本身不是 headline error；但较多 provisional entry 会
增加后续人工整合成本，属于质量诊断。

## 6. 结论

- 冻结 eligibility 的运行行为：**通过**。
- V4 输出结构和本地 gate：**通过**。
- control/comparator 泄漏：**未发现**。
- strict owner misbinding：**未发现**。
- 确定的 launch-core 完整性问题：**1 个 FN（second instar 丢失）**。
- 需人工复核的结果绑定风险：**1 类**。

paper03 没有在本次运行前建立 V4 预冻结 Gold，因此本报告不发布 TP、precision、
recall 或 F1；事后为该输出制作 Gold 再给出 headline 分数会产生过拟合风险。

运行结果 JSON SHA-256：
`CEEADE6FFC995C42FFC96A7DE21E8BA081144CD4F7DE259D55FD630E8BEAD262`

