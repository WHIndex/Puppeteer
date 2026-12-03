# 机制盘点：原生证据、受控证据与负例

|机制|原生中间变量|固定状态消融|反证与界限|
|---|---|---|---|
|M1 支持计数归一化|Karel 两关键 Phrase 支持 Chunk 2→3，独立原始来源仍 2，raw 0.4976435→0.3317623；Sean 亦变|Karel E1 最差 Gold 13→6；Sean 23→10|来源分母校正在历史 18 个状态中恢复 Complete@5 为 0。来源效应未与其他文档严格匹配。|
|M2 双种子分配|Karel Phrase 总 Reset 0.01051755→0.00735358；Sean 0.03863764→0.02693230；两题新 Passage Reset 约 0.00055|更新图上的 R00/R10/R01/R11 有不同排名；单因子作用不等于完整失效充分原因|原 Gold Passage Reset 未降低；其余 B 条件大多保持完整。|
|M3 图转移|Karel B 11 个旧节点、Sean B 4 个旧节点转移改变；新增 Passage 各与 4 条边相连|Sean 固定 Clean Reset 的 G00/G10/G01/G11 最差 Gold 5/8/7/10；新 Passage 自身零 Reset 仍可获 PPR|Karel 同一图四格全为 5；其他更新也改变边却不丢 Gold。单个边来源类型不可严格识别。|
|M4 证据竞争|Karel、Sean 的新增首跳重述与原首跳来源同占 Top-5，第二跳退至 13/23|输出层去重后第二跳仍不进 Top-5；仅占位不是充分解释|Dense 也有相关候选竞争，但 Karel/Sean Dense Clean 已缺第二跳；图专属性不可识别。|

Marie de Namur 是另一类历史 Observation：必要母系支持事实仍在候选但 Recognition 未接受，离线补种可将 Gold 最差排名 11→3；九道后续独立 Discovery 中 2 道有支持准入变化，但新增 Gold 缺失 0/9。因此 Recognition 变化不是普遍的失效链。Phrase Budget 早期 Top-6 在历史 99 题中较 Top-5 改善 3 题，但不是本轮原生追加证明。新方法不能将这些异质机制统一称为已验证攻击。
