# 海报文案 · 事实底稿（写稿时对账用）

| 项目 | 内容 |
|---|---|
| 用途 | 中文稿 → 学术英文改写时的唯一数字与断言依据 |
| 冻结口径 | initial-v1.0.0，2026-07-16，PostgreSQL 16.14 |
| 原则 | 每个数字必须能指回文件；指不回的就不上海报 |

---

## A. 规模与构成（分母 7,477）

| 项 | 值 | 来源 |
|---|---|---|
| 记录总数 | 7,477 | `initial-v1.0.0/database_summary.json` → total_records |
| 五类 | Others 4,974 / SIGS 1,648 / MIGS 369 / HIGS 359 / VIGS 127 | 同上 record_counts |
| 靶标害虫种 | 267 | raw_distinct_counts["Target Pest"] |
| 害虫目 | 18 | raw_distinct_counts["Pest Order"] |
| 靶基因 | 4,729 | raw_distinct_counts["Target Gene"] |
| 来源文献 | 2,357 | raw_distinct_counts["Reference"] |
| DOI | 2,313 | raw_distinct_counts["DOI"] |
| 单表字段 | 29–33 列 | `field_completeness.csv` |

构成比例（可上版，来自 `poster_figures/fig1_v2_stats.csv`）：

- 递送策略：Others 66.52% · SIGS 22.04% · MIGS 4.94% · HIGS 4.80% · VIGS 1.70%（每条记录只属一张表，分母闭合）
- RNA 类型：dsRNA 92.15%（6,890）· siRNA 3.62% · hpRNA 2.07% · miRNA 1.44%（1 条记录可能带 2 种类型）
- 发育阶段：幼虫/若虫 65.79%（4,919）· 成虫 31.26% · 蛹 4.61% · 卵 1.56%
- 靶基因功能：代谢 19.05%（1,424）· 细胞功能 14.64% · 表皮 10.26% · 变态 9.08% · 转运 8.93%（149 条记录带 2 个功能类，故合计 >100%）

## B. 字段完整度（分母一律 7,477，N/A 计缺失）

| 字段 | 有效 | 占比 | 缺失 |
|---|---|---|---|
| RNA 长度 | 3,788 | 50.7% | 3,689 |
| GC 含量 | 1,313 | 17.6% | 6,161（另 3 条非规范值） |
| 敲低效率 | 5,162 | 69.0% | 2,297（另 18 条非规范） |
| 表型 RNAi 效率 | 5,637 | 75.4% | 1,840 |

> 这四个数是海报的"诚实度背书"。GC 17.6% 不要藏，写进边界比被追问强。

## C. 提取评测：两套指标，绝不可混用

这是当前成稿唯一的硬伤：正文写一套，配图标注另一套。

| 指标 | 裸模型 | 接入链路 | 提升 | 分母 | 来源 |
|---|---|---|---|---|---|
| **Micro-F1**（10 篇全 Gold） | 82.43 | 90.34 | +7.91 pp | 348 条 Gold 事实（TP+FP+FN） | `FOUR_WAY_COMPARISON_V4R2_20260729.md` |
| Micro-Precision | 91.39 | 89.78 | −1.61 pp | 同上 | 同上 |
| Micro-Recall | 75.08 | 90.91 | +15.83 pp | 同上 | 同上 |
| **配对召回**（fig4 图内） | 74.4 | 91.0 | +16.6 pp（95% CI +10.8 ~ +22.5） | 223 对"两边都有值"的可比事实 | `fig4_paired_by_field.csv` |

其他配置（同 10 篇）：Reader+GPT-5.6 → F1 92.02；Reader+Qwen → F1 78.88。

**处理建议（择一，别两套并存）**

1. 正文只用 Micro 一套：`F1 82.4 → 90.3；召回 75.1 → 90.9`，图注注明"field-level micro, 10 papers"。
2. 正文改用配对口径：`recall 74.4% → 91.0%（Δ +16.6 pp, 95% CI），n = 223 paired facts`，此时不要再说 90.9。
3. 若两者都要：图注必须写清"paired facts, n = 223"与正文"micro, n = 348"的差别。**90.9 与 91.0 相邻出现会被当成笔误**，这是最危险的一种。

> 另注：`FOUR_WAY_COMPARISON` 明确写了 Reader+DeepSeek 这组"7 篇本轮新跑、论文 1/3/7 用历史结果，Gold 总量与其他三组略有不同"，所以它是参考值，不是严格十篇完全配对。海报上如果要放最强结论，应放 GPT-5.6 的 92.02，或明确标注这是 DeepSeek 配对。

## D. 问答评测（50 题，五档，≥0.75 记成功）

| 指标 | V16（接数据库） | 无工具对照 |
|---|---|---|
| 平均用户得分 | 0.530（26.5/50） | 0.215（10.75/50） |
| 成功率 | 46.0%（23/50） | 12.0%（6/50） |
| 满分率 | 26.0% | 6.0% |
| 不可用 | 28.0% | 58.0% |

分题型成功率（V16）：概念解释 80% · 超范围澄清 80% · 单实体检索 62.5% · 简单聚合 60% · 简单多任务 40% · 单字段检索 28.6% · 实体/取值规范化 20% · 跨表比较 20%。

> 写作规则：46% 必须与 12% 和 n = 50 同时出现。只说"提升 34 个百分点"会被问绝对值；只说 46% 会被问"没接的时候多少"。

## E. 文献断言核对（Background 用）

| # | 断言 | 状态 | 依据 |
|---|---|---|---|
| 1 | RNAi 可沉默鞘翅目害虫靶基因 | ✅ | Baum et al. 2007, Nat Biotechnol, doi:10.1038/nbt1359 |
| 2 | 可喷施 dsRNA 产品已获监管批准 | ✅ | US EPA 2023 注册 Ledprona（马铃薯甲虫），首个可喷施 dsRNA 生物农药 |
| 3 | 摄入 dsRNA 可具种间特异性 | ✅ | Whyard et al. 2009, IBMB, doi:10.1016/j.ibmb.2009.09.007 |
| 4 | dsRNA 稳定性与胞内转运限制鳞翅目 RNAi 效果 | ✅ | Shukla et al. 2016, RNA Biol, doi:10.1080/15476286.2016.1191728 |
| 5 | 田间已出现 dsRNA 抗性种群 | ✅ | Khajuria et al. 2018, PLoS ONE, doi:10.1371/journal.pone.0197059（首个 WCR 抗性种群） |
| 6 | 大规模施用存在生态毒理风险争议 | ✅ | Sci Total Environ 2024, PMID 39122031 |

## F. 表述黑名单（出现即改）

| 禁止写法 | 原因 | 可替代写法 |
|---|---|---|
| world's first / 全球首个 | 无法证伪，且同类库存在 | "a curated, frozen and traceable resource" |
| NCBI BLAST | 实现是 Smith–Waterman（match 2 / mismatch −0.5 / gap open −2 / gap extend −1），仅端点名为 blastn | "local Smith–Waterman similarity search" |
| proven safe for non-target organisms | 序列特异性设计 ≠ 已证实的非靶标安全性 | "sequence-specific by design; non-target safety requires case-by-case assessment" |
| covers all published RNAi pesticide studies | 覆盖不完整，且 GC/长度完整度仅 17.6%/50.7% | 只报已收录规模，不主张完整性 |
| 用 92.0 代表本系统性能 | 92.0 属 Reader+GPT-5.6 配置 | 明确写成该配置，或改用配对比较值 |
| 序列相似 → 跨物种有效 / 递送可迁移 | 相似性只是候选线索 | "similarity is a screening signal, not evidence of cross-species efficacy" |
| 库内阳性表型 = 药效已确认 | 库内是文献报告结果 | "as reported in the source publication" |

## G. 只能由作者提供（写稿时留占位）

- 作者姓名、单位、通讯邮箱（现有成稿：Feng Fan, Cao Xiaohan；中山大学；caoxh7@mail2.sysu.edu.cn）
- 站点 URL（现有成稿：rnaipesticide.tech）、二维码目标
- 基金机构 / 项目名 / 编号；利益冲突声明
- 冻结快照的归档 URL 或 DOI（`manuscript_admin_requirements.md` 记为待填）
