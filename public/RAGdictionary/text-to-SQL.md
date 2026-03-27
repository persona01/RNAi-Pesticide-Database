# Text-to-SQL 问答对训练集

本文件为 RNAi 数据库 AI 助手的 Text-to-SQL 能力提供训练样本。  
所有 SQL 均基于真实数据库表结构和字段值编写，可直接测试执行。

---

## 一、单表基础查询

### 1.1 按物种筛选
**Q**: 数据库中有多少条针对桃蚜 (*Myzus persicae*) 的 SIGS 实验记录？  
**SQL**:
```sql
SELECT COUNT(*) FROM sigs WHERE "Target Pest" = 'Myzus persicae';
```

**Q**: 列出所有针对棉铃虫 (*Helicoverpa armigera*) 的 HIGS 实验中使用的靶标基因。  
**SQL**:
```sql
SELECT DISTINCT "Target Gene" FROM higs WHERE "Target Pest" = 'Helicoverpa armigera';
```

**Q**: 在 VIGS 表中，哪些害虫属于鳞翅目 (Lepidoptera)？  
**SQL**:
```sql
SELECT DISTINCT "Target Pest" FROM vigs WHERE "Pest Order" = 'Lepidoptera';
```

### 1.2 按发育阶段筛选
**Q**: SIGS 中针对成虫 (Adult) 阶段的实验有哪些靶标基因？  
**SQL**:
```sql
SELECT DISTINCT "Target Gene" FROM sigs WHERE "Pest Developmental Stage" = 'Adult';
```

**Q**: 有多少 others 表的实验是在幼虫二龄期进行的？  
**SQL**:
```sql
SELECT COUNT(*) FROM others WHERE "Pest Developmental Stage" LIKE '%2nd instar%';
```

### 1.3 按基因类型/功能筛选
**Q**: 在 SIGS 表中，靶向代谢类基因 (Metabolism) 的实验有多少条？  
**SQL**:
```sql
SELECT COUNT(*) FROM sigs WHERE "Gene Type" LIKE '%Metabolism%';
```

**Q**: 在 MIGS 实验中，有哪些靶标基因的功能与变态发育 (Metamorphosis) 相关？  
**SQL**:
```sql
SELECT DISTINCT "Target Gene", "Gene Function" FROM migs WHERE "Gene Type" LIKE '%Metamorphosis%';
```

### 1.4 按 RNA 类型筛选
**Q**: SIGS 中使用 siRNA 的实验一共有多少条？  
**SQL**:
```sql
SELECT COUNT(*) FROM sigs WHERE "RNA Type" = 'siRNA';
```

**Q**: 使用了 hpRNA（发夹RNA）的 SIGS 实验涉及哪些害虫物种？  
**SQL**:
```sql
SELECT DISTINCT "Target Pest" FROM sigs WHERE "RNA Type" = 'hpRNA';
```

---

## 二、效能与表型查询

### 2.1 按敲低效率筛选
**Q**: SIGS 中基因敲低效率为 High 的实验有多少？  
**SQL**:
```sql
SELECT COUNT(*) FROM sigs WHERE "Knockdown Efficiency" LIKE 'High%';
```

**Q**: MIGS 中基因敲低效率为 Low 的实验涉及哪些害虫和靶标基因？  
**SQL**:
```sql
SELECT "Target Pest", "Target Gene", "Knockdown Efficiency" FROM migs WHERE "Knockdown Efficiency" LIKE 'Low%';
```

### 2.2 按实验结果筛选
**Q**: SIGS 中实验结果为致死 (Lethality) 的条目有多少条？  
**SQL**:
```sql
SELECT COUNT(*) FROM sigs WHERE "Phenotype" LIKE '%Lethality%';
```

**Q**: 哪些 HIGS 实验导致了生殖毒性 (Reproductive Toxicity) 的结果？  
**SQL**:
```sql
SELECT "Target Pest", "Target Gene", "Transgenic Plant", "Phenotypic Result"
FROM higs WHERE "Phenotype" LIKE '%Reproductive Toxicity%';
```

**Q**: 在 others 表中，标注为无效 (Ineffective) 的实验比例是多少？  
**SQL**:
```sql
SELECT
  ROUND(CAST(SUM(CASE WHEN "Phenotype" = 'Ineffective' THEN 1 ELSE 0 END) AS REAL) / COUNT(*) * 100, 2) AS ineffective_pct
FROM others;
```

### 2.3 高效 + 致死组合查询
**Q**: 找出 SIGS 中基因敲低效率为 High 且具有致死表型的所有实验记录。  
**SQL**:
```sql
SELECT "ID", "Target Pest", "Target Gene", "Knockdown Efficiency", "Phenotype", "Phenotypic Result"
FROM sigs
WHERE "Knockdown Efficiency" LIKE 'High%' AND "Phenotype" LIKE '%Lethality%';
```

---

## 三、递送系统与实验条件查询

### 3.1 SIGS 递送材料
**Q**: SIGS 中使用纳米颗粒 (Nanoparticle) 递送的实验有哪些？  
**SQL**:
```sql
SELECT "ID", "Target Pest", "Target Gene", "Delivery Material", "Knockdown Efficiency", "Phenotype"
FROM sigs WHERE "Delivery Material" LIKE '%Nanoparticle%';
```

**Q**: SIGS 实验中都使用了哪些递送材料？各有多少条记录？  
**SQL**:
```sql
SELECT "Delivery Material", COUNT(*) AS cnt
FROM sigs WHERE "Delivery Material" IS NOT NULL AND "Delivery Material" != ''
GROUP BY "Delivery Material" ORDER BY cnt DESC;
```

### 3.2 HIGS 转化方法
**Q**: HIGS 中使用农杆菌介导 (Agrobacterium-mediated) 转化的实验都用了哪些宿主植物？  
**SQL**:
```sql
SELECT DISTINCT "Transgenic Plant" FROM higs WHERE "Transformation Method" LIKE '%Agrobacterium%';
```

**Q**: 以拟南芥 (*Arabidopsis thaliana*) 作为转基因宿主的 HIGS 实验有多少条？  
**SQL**:
```sql
SELECT COUNT(*) FROM higs WHERE "Transgenic Plant" LIKE '%Arabidopsis thaliana%';
```

### 3.3 MIGS 微生物载体
**Q**: MIGS 中使用大肠杆菌 HT115 作为微生物载体的实验有多少条？  
**SQL**:
```sql
SELECT COUNT(*) FROM migs WHERE "Microbe" LIKE '%HT115%';
```

**Q**: MIGS 表中都用了哪些微生物类别？各类别的实验数量是多少？  
**SQL**:
```sql
SELECT "Microbe Category", COUNT(*) AS cnt
FROM migs WHERE "Microbe Category" IS NOT NULL AND "Microbe Category" != ''
GROUP BY "Microbe Category" ORDER BY cnt DESC;
```

### 3.4 VIGS 病毒载体
**Q**: VIGS 中使用烟草脆裂病毒 (Tobacco Rattle Virus) 的实验涉及哪些害虫？  
**SQL**:
```sql
SELECT DISTINCT "Target Pest" FROM vigs WHERE "Virus" LIKE '%Tobacco Rattle Virus%';
```

### 3.5 实验环境筛选
**Q**: SIGS 中在田间条件 (Field) 下进行的实验有哪些？  
**SQL**:
```sql
SELECT "ID", "Target Pest", "Target Gene", "Experimental Environment", "Knockdown Efficiency"
FROM sigs WHERE "Experimental Environment" LIKE '%Field%';
```

### 3.6 Others 施用方法
**Q**: Others 表中通过注射 (Injection) 方式施用的实验有多少条？  
**SQL**:
```sql
SELECT COUNT(*) FROM others WHERE "Application Method" = 'Injection';
```

**Q**: Others 表中各施用方法的记录数量分布是怎样的？  
**SQL**:
```sql
SELECT "Application Method", COUNT(*) AS cnt
FROM others WHERE "Application Method" IS NOT NULL AND "Application Method" != ''
GROUP BY "Application Method" ORDER BY cnt DESC;
```

---

## 四、跨维度组合查询

### 4.1 物种 + 效率 + 表型
**Q**: 针对马铃薯甲虫 (*Leptinotarsa decemlineata*) 且基因敲低效率为 High 的所有 SIGS 实验中，具体的表型结果是什么？  
**SQL**:
```sql
SELECT "Target Gene", "Knockdown Efficiency", "Phenotype", "Phenotypic Result"
FROM sigs
WHERE "Target Pest" = 'Leptinotarsa decemlineata' AND "Knockdown Efficiency" LIKE 'High%';
```

### 4.2 转基因植物 + 害虫 + 基因
**Q**: 用棉花 (*Gossypium hirsutum*) 作为宿主的 HIGS 实验中，针对烟粉虱 (*Bemisia tabaci*) 沉默了哪些基因？  
**SQL**:
```sql
SELECT DISTINCT "Target Gene", "Gene Type", "Gene Function"
FROM higs
WHERE "Transgenic Plant" LIKE '%Gossypium hirsutum%' AND "Target Pest" = 'Bemisia tabaci';
```

### 4.3 微生物类型 + 害虫目
**Q**: MIGS 中使用酵母 (Yeast) 作为载体且害虫属于鞘翅目 (Coleoptera) 的实验有哪些？  
**SQL**:
```sql
SELECT "ID", "Target Pest", "Microbe", "Target Gene", "Knockdown Efficiency", "Phenotype"
FROM migs
WHERE "Microbe Category" = 'Yeast' AND "Pest Order" = 'Coleoptera';
```

### 4.4 RNA 类型 + 环境 + 效率
**Q**: 在温室 (Greenhouse) 条件下使用 dsRNA 且敲低效率为 High 的 SIGS 实验有哪些？  
**SQL**:
```sql
SELECT "ID", "Target Pest", "Target Gene", "Phenotypic Result"
FROM sigs
WHERE "Experimental Environment" LIKE '%Greenhouse%'
  AND "RNA Type" = 'dsRNA'
  AND "Knockdown Efficiency" LIKE 'High%';
```

---

## 五、统计与聚合查询

### 5.1 害虫目分布统计
**Q**: SIGS 中各害虫目的实验数量分布是怎样的？  
**SQL**:
```sql
SELECT "Pest Order", COUNT(*) AS cnt
FROM sigs WHERE "Pest Order" IS NOT NULL AND "Pest Order" != ''
GROUP BY "Pest Order" ORDER BY cnt DESC;
```

### 5.2 基因类型分布
**Q**: Others 表中最常被靶向的基因类型 (Gene Type) 前 5 名是什么？  
**SQL**:
```sql
SELECT "Gene Type", COUNT(*) AS cnt
FROM others WHERE "Gene Type" IS NOT NULL AND "Gene Type" != ''
GROUP BY "Gene Type" ORDER BY cnt DESC LIMIT 5;
```

### 5.3 各表数据量统计
**Q**: 数据库中各个表分别有多少条实验记录？  
**SQL**:
```sql
SELECT 'sigs' AS "Table", COUNT(*) AS cnt FROM sigs
UNION ALL SELECT 'higs', COUNT(*) FROM higs
UNION ALL SELECT 'migs', COUNT(*) FROM migs
UNION ALL SELECT 'vigs', COUNT(*) FROM vigs
UNION ALL SELECT 'others', COUNT(*) FROM others;
```

### 5.4 高效实验占比
**Q**: 在 MIGS 所有实验中，基因敲低效率为 High 的占比是多少？  
**SQL**:
```sql
SELECT
  ROUND(CAST(SUM(CASE WHEN "Knockdown Efficiency" LIKE 'High%' THEN 1 ELSE 0 END) AS REAL) / COUNT(*) * 100, 2) AS high_eff_pct
FROM migs;
```

### 5.5 特定害虫的跨表实验数量
**Q**: 棉铃虫 (*Helicoverpa armigera*) 在各个表中分别有多少条实验记录？  
**SQL**:
```sql
SELECT 'sigs' AS "Table", COUNT(*) AS cnt FROM sigs WHERE "Target Pest" = 'Helicoverpa armigera'
UNION ALL SELECT 'higs', COUNT(*) FROM higs WHERE "Target Pest" = 'Helicoverpa armigera'
UNION ALL SELECT 'migs', COUNT(*) FROM migs WHERE "Target Pest" = 'Helicoverpa armigera'
UNION ALL SELECT 'vigs', COUNT(*) FROM vigs WHERE "Target Pest" = 'Helicoverpa armigera'
UNION ALL SELECT 'others', COUNT(*) FROM others WHERE "Target Pest" = 'Helicoverpa armigera';
```

---

## 六、文献与溯源查询

### 6.1 按 DOI 查询
**Q**: 查找 DOI 为某篇特定文献的所有 SIGS 实验数据。  
**SQL**:
```sql
SELECT * FROM sigs WHERE "DOI" = '10.xxxx/xxxxxxx';
```

### 6.2 关键词搜索 Notes
**Q**: SIGS 实验中 Notes 栏提到 "nanoparticle" 的记录有哪些？  
**SQL**:
```sql
SELECT "ID", "Target Pest", "Target Gene", "Notes"
FROM sigs WHERE "Notes" LIKE '%nanoparticle%';
```

### 6.3 查询引用来源
**Q**: 列出 HIGS 中引用次数最多的 10 篇文献。  
**SQL**:
```sql
SELECT "Reference", COUNT(*) AS cnt
FROM higs WHERE "Reference" IS NOT NULL AND "Reference" != ''
GROUP BY "Reference" ORDER BY cnt DESC LIMIT 10;
```

---

## 七、序列与结构查询

### 7.1 按 GC 含量范围筛选
**Q**: SIGS 中 GC 含量在 40% 到 50% 之间的 dsRNA 记录有哪些？  
**SQL**:
```sql
SELECT "ID", "Target Pest", "Target Gene", "GC Content", "RNA Length"
FROM sigs
WHERE CAST(REPLACE("GC Content", '%', '') AS REAL) BETWEEN 40 AND 50;
```

### 7.2 按 RNA 长度筛选
**Q**: SIGS 中 RNA 长度超过 500 bp 的实验有哪些？  
**SQL**:
```sql
SELECT "ID", "Target Pest", "Target Gene", "RNA Length", "Knockdown Efficiency"
FROM sigs
WHERE CAST("RNA Length" AS INTEGER) > 500;
```

### 7.3 按 Accession 号查询
**Q**: 查找 GenBank 登录号为某个特定值的实验记录。  
**SQL**:
```sql
SELECT * FROM sigs WHERE "Accession" = 'XM_XXXXXXX';
```
