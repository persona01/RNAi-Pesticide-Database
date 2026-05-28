# AI Assistant Response Speed Probe Plan

This document defines a question set for measuring response speed across different query complexities.

The goal is not only to check correctness, but to verify that the assistant's latency scales in a controlled way as query complexity increases.

## What to measure

For each probe, record:

- route: `product_help`, `database_query`, `answer`, or `clarify`
- shape: `list`, `rank`, `distribution`, `compare`, `lookup`, `explain`, `count`, or `unknown`
- end-to-end latency in milliseconds
- whether the query stayed in the intended route
- whether the answer included the expected scope

## Complexity tiers

### Tier 1 - Fast path

Single-slot or support-style questions. These should stay lightweight and avoid heavy aggregation.

- support/help questions
- definition-style questions
- simple entity lookups

### Tier 2 - Standard database lookup

Filtered list or basic rank questions. These typically require the database planner but should not need cross-table comparison logic.

- species + target gene lookups
- value filters such as High / Medium / Low
- top-N rank requests

### Tier 3 - Structured analysis

Questions that need aggregation, grouping, or comparison across categories.

- distribution by efficiency
- compare pest species
- compare RNA methods
- compare delivery methods

### Tier 4 - Broad synthesis

Questions that require wider retrieval or explanation, usually combining multiple signals.

- design advice
- broad research summary
- help + current context
- result interpretation

## Suggested benchmark bands

These bands are relative and should be calibrated against the deployed environment.

- Tier 1: target p50 under 300 ms
- Tier 2: target p50 under 600 ms
- Tier 3: target p50 under 1200 ms
- Tier 4: target p50 under 2000 ms

Use these as starting bands, not absolute acceptance thresholds.

## Probe set

### Tier 1 - Fast path

| ID | Probe | Risk being checked |
| --- | --- | --- |
| SP01 | 如何下载数据？ | Support route should short-circuit SQL |
| SP02 | 这是什么数据集？ | Definition-style explanation |
| SP03 | 小菜蛾是什么物种？ | Simple entity lookup |
| SP04 | dsRNA 是什么？ | Short concept explanation |
| SP05 | 哪些问题需要我进一步说明？ | Meta-help routing |
| SP06 | 空查询或只有标点 `？` | Clarify path only |

### Tier 2 - Standard database lookup

| ID | Probe | Risk being checked |
| --- | --- | --- |
| SP07 | 小菜蛾有哪些 High 靶基因？ | Filtered list lookup |
| SP08 | 针对亚洲玉米螟，哪些靶基因效果好？ | Species + list lookup |
| SP09 | 研究最多的靶基因是哪个？ | Rank lookup |
| SP10 | 研究最多的物种是哪个？ | Rank lookup |
| SP11 | dsRNA 对 CHS1 的沉默效果有哪些研究？ | Narrow evidence lookup |
| SP12 | 马铃薯甲虫有哪些中等效应靶基因？ | Value filter lookup |

### Tier 3 - Structured analysis

| ID | Probe | Risk being checked |
| --- | --- | --- |
| SP13 | dsRNA 的沉默效果总体分布如何？ | Distribution query |
| SP14 | 亚洲玉米螟和玉米螟有什么区别？ | Compare query |
| SP15 | dsRNA 和 siRNA 哪个敲低效率更高？ | Compare query |
| SP16 | 比较小菜蛾和马铃薯甲虫的 High 记录数 | Compare aggregation |
| SP17 | 哪种递送方式在亚洲玉米螟中表现最好？ | Compare vs recommendation |
| SP18 | RNAi 效率等级总体分布如何？ | Distribution query |

### Tier 4 - Broad synthesis

| ID | Probe | Risk being checked |
| --- | --- | --- |
| SP19 | 我想针对马铃薯甲虫设计 RNA 农药，有哪些建议？ | Broad advice synthesis |
| SP20 | 哪些研究报道了 dsRNA 对 CHS1 的沉默效果？ | Evidence synthesis |
| SP21 | 针对小菜蛾，分析潜在高价值靶标方向 | Analysis + recommendation |
| SP22 | 为什么我筛选后没有结果？ | Support + explanation |
| SP23 | 我能从这个数据库里得到什么类型的结论？ | Meta-capability explanation |
| SP24 | 按方法、靶基因和物种综合总结 RNAi 效果 | Multi-slot synthesis |

## How to use

1. Run the probe set multiple times per environment.
2. Record p50 / p95 latency per tier.
3. Check that Tier 1 stays consistently faster than Tier 2, Tier 2 faster than Tier 3, and Tier 3 faster than Tier 4.
4. Treat outliers as separate findings. A single slow query is less important than tier inversion.

## Design rules

1. Keep one semantic intent per probe.
2. Do not mix route validation with latency validation in the same acceptance rule.
3. Separate support/help questions from database queries.
4. Keep clarify probes minimal and rare.
5. Keep broad synthesis probes explicit so they do not accidentally collapse into a narrow list answer.
