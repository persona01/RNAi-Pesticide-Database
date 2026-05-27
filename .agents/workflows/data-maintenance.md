---
description: RNAi 数据库数据维护标准化流程
---

# RNAi 数据库数据维护流程 (Standard Maintenance Workflow)

本指南介绍了对子库数据进行全生命周期维护的标准步骤。

### 1. 前置准备与备份
// 及时的备份是数据安全的第一保障
在进行任何大规模修改前，请务必备份数据库。
```powershell
cp backend/rnai.db backend/rnai.db.bak
```

### 2. 数据导入 (Importing Data)
使用 `db_import.py` 将清洗好的 CSV 文件导入指定的表。
// turbo
```powershell
python backend/backend_operator/db_import.py public/data/XXXX_update_ultimately.csv [tablename] --mode replace
```

### 3. DOI 获取与标题校验 (DOI & Reference Enrichment)
批量获取缺失的 DOI，并自动核对/补充不完整的论文标题。
// turbo
```powershell
python backend/backend_operator/doi_manager.py fetch-remote [tablename]
```

### 4. 分类 ID 填充 (Taxonomy ID Enrichment)
调用 NCBI API 自动填充 Microbe, Plant, Virus, Pest 的 Taxonomy ID。
// turbo
```powershell
python backend/backend_operator/taxonomy_manager.py [tablename]
```
> [!TIP]
> 如果部分 ID 已经存在但需要强制重新覆盖，请添加 `--force` 参数。

### 5. 害虫目填充 (Pest Order Enrichment)
根据害虫名称自动填充其所属的“目 (Order)”，并记录任何手动填写的冲突。
// turbo
```powershell
python backend/backend_operator/orders_update.py
```

### 6. 空值标准化 (Standardizing Null Values)
将所有 NULL 或空字符串字段转换为 "N/A"（跳过序列和图片列）。
// turbo
```powershell
python backend/backend_operator/db_cleanup.py fill-na [tablename]
```

### 7. 序列提取与二级结构预测 (Sequence & Structure Processing)
如果导入了新的序列，需要重新执行预测流：
// turbo
```powershell
python backend/backend_operator/sequences_extract.py
# 导出后需在外部运行预测工具，再导入结果：
python backend/backend_operator/structures_update.py --csv public/data/mRNA_sequence.csv
```

### 8. ID 重格式化 (ID Reformatting)
确保所有 ID 遵循统一的编码规范 (如 RNAI_MIGS_00001)。
// turbo
```powershell
python backend/backend_operator/db_cleanup.py reformat-ids [tablename]
```

---
> [!IMPORTANT]
> 维护完成后，请刷新前端页面并随机抽查 5-10 条记录，核对 Detail 页面的字段显示是否正确，以及 tooltip 提示是否生效。
