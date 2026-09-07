# 论文 01：AI Reader v5 真实 DeepSeek 路径独立审查

## 结论

公开输出召回尚可，但精度很低。核心原因不是合并或拆分，而是大量对照组和非目标生物安全实验被投影成当前 SIGS 目标记录。

| 指标 | 结果 |
|---|---:|
| Gold 字段事实 | 57 |
| TP | 29 |
| FP（unsupported） | 25 |
| FP（misbound） | 148 |
| FN | 28 |
| Precision | 0.1436 |
| Recall | 0.5088 |
| F1 | 0.2239 |
| Category F1 | 1.0000 |
| Binding accuracy | 0.1638 |

## 主要错误

1. `Euphydryas aurinia`、`Bombus terrestris`、`Macrolophus pygmaeus` 是原文明示的 biosafety/non-target assessment，却被公开投影为目标记录。
2. Kanamycin dsRNA 是 negative control，water 是 control；这些关系同样被错投影。上述错误均按“错误所有者＋字段＋语义值”去重。
3. `effective/high/moderate/low` 等效率等级没有冻结转换规则，不能从百分比自行换算，按 unsupported 处理。
4. 主要遗漏包括第四龄幼虫、KX519762、naked dsRNA 无载体处理、Cy3 标记剂量、day 30/根暴露时程，以及稳定性环境、结果和冻结 Notes。
5. 合并、拆分、重复未扣分；同字段中的独立死亡率/羽化率按事实拆开匹配。

## 完整性

- Gold SHA-256：`b33e23b11da40fe6dfd6f2e9d2a90ce8436cb7720f879e916eb4365489f34c12`
- Prediction SHA-256：`f9dcf728c23e1f593818eec8a36cfed960f6110481d8413c0ea9f380fc2c3c60`
- 覆盖 Gold 57/57；审查全部 21 个预测物理列、608 个字段出现（139 个字面唯一列值）。
- 该历史 JSON 当时通过了现已退役并删除的 V2 judgment schema；TP/FP/FN 与逐项贡献、57 项 loss 在该历史口径下完全对账。当前正式评估仅采用 V4。
- v5 只保存平面投影，未命中 Gold 无法再定位 evidence→observation→arm 的首次丢失阶段，因此严格记为 `not_observable`。
