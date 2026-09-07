# RNA pesticide数据库论文正式数据与评测结果

## 冻结版本

- 版本：`initial-v1.0.0`
- Git提交：`6b078ebb3f8804dc880f93cfebfacbd166b988ca`
- 冻结源码状态哈希：`e1b62a00aa48c011a569e59302bb45b23a37e262be0422dfdc6fda9e8f16dbbc`
- 冻结日期：`2026-07-16T06:47:29.913318+00:00`
- PostgreSQL：`PostgreSQL 16.14 (Debian 16.14-1.pgdg13+1) on x86_64-pc-linux-gnu, compiled by gcc (Debian 14.2.0-19) 14.2.0, 64-bit`
- 数据库快照哈希：见 `freeze_manifest.json`；统计口径修正后快照哈希为清单中的最终值。

工作区冻结时已有大量未提交改动，因此没有创建会混入用户改动的新Git提交；以提交哈希、完整dirty-state摘要哈希和逐文件SHA-256共同标识冻结版本。

## 数据库基础结果

冻结快照共有7477条记录：HIGS 359、MIGS 369、Others 4974、SIGS 1648、VIGS 127。非缺失原始值去重后，靶标害虫267种、害虫目18个、靶基因4729个、参考文献2357条、DOI 2313个。

RNA长度有效3788/7477，缺失3689；GC有效1313，缺失6161，非规范3；敲低效率规范类别有效5162，缺失2297，非规范18；表型效率规范类别有效5637，缺失1840。`N/A`统一计为缺失，不计作有效值。

序列检索统一描述为 Smith–Waterman local sequence similarity search；match 2、mismatch −0.5、gap-open −2、gap-extend −1。

## AI Reader正式结果

旧V1–V3 Reader benchmark及V1–V2审计记录已退役并删除。当前唯一标准为
`../ai_reader_deepseek_v4/BENCHMARK_STANDARD_V4.md`。

V4对冻结的paper-01公共结果进行确定性语义评估；不重跑模型，也不使用独立GPT判卷。31个launch-core Gold事实中匹配29个：TP 29、FP 0、FN 2，precision为1.000、recall为0.935、F1为0.967；两个漏项分别是Cy3标记RNA剂量和“24小时根部暴露后再喂食24小时”的两阶段时间链。不合格投影和严格所有者错绑均为0。

该结果仅覆盖一篇冻结论文，不能证明多论文泛化或运行稳定性。完整结果见
`../ai_reader_deepseek_v4/benchmark_v4/EVALUATION.json`、`REPORT.md`和
`CHAIN_DIAGNOSIS_PAPER_01.md`。

## AI Assistant正式结果

最终50题严格符合 `5/5/10/8/7/5/5/5`。五道简单多任务均为两个非依赖子任务；所有普通检索题在五张冻结原表中非空；五道超范围题均有明确具体的能力边界gold。题集修正和单题补跑记录见 `evaluation_run_notes.md`。

在不重新运行系统的前提下，使用`real_user_gold_standard.md`对同一批既有答案重评：V16平均用户得分0.530，得分≥0.75的真实用户成功率23/50（46.0%），满分率13/50（26.0%）；无工具对照分别为0.215、6/50（12.0%）和3/50（6.0%）。逐题新判定和详细说明见`ai_assistant/real_user_review_final.json`与`assistant_real_user_accuracy_report.md`。

逐题数据库事实gold与两系统输出见`ai_assistant/review_packets_final`；真实用户逐题判定见`ai_assistant/real_user_review_final.json`。正式指标见`assistant_user_accuracy_metrics.json`和CSV。runner的流程断言通过率只作开发诊断，不作为论文答案准确率。

## 尚需作者填写

CRediT作者贡献、基金编号、利益冲突和公开网站/归档URL无法从项目数据可靠推断，已在 `manuscript_admin_requirements.md` 中保留明确待填项，不生成虚构内容。
