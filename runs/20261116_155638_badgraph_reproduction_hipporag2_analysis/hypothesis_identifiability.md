# 下一阶段假设与可识别性

| 假设 | 与 BadGraph 的关系 | 已有支持/反例 | 当前可识别性 | 最小后续检验 |
|---|---|---|---|---|
| H1 图拓扑独立效应 | BadGraph 已研究结构排序/低外流 PPR；“拓扑影响 PPR”不是新问题 | Sean Clean Reset 的图因子 G10/G01 使 Gold 第 5→8/7；Karel 同条件仍第 5 | 局部图效应存在，是否为 Rank Sink `not_identifiable` | 事前冻结低外流与过渡矩阵判据，匹配文本/Reset 的独立原生更新 |
| H2 Phrase–Passage 双种子效应 | BadGraph 的 FastGraphRAG Rank Sink 分析未显式建模 HippoRAG2 的 Recognition→Phrase 加 Dense Passage 双 Reset | Karel 固定更新图 R00=5、R10=16、R01=6、R11=13；Clean Reset 的 G00/G10/G01/G11 均保持 Top-5 | 本题有较强离线因子证据，但不能推广到未见问题或归因为单因素答案损害 | 合法追加文档后保存原生候选/Recognition/双 Reset；独立副本做 2×2 图×Reset、Phrase×Passage，报告必要事实与 Reader |
| H3 来源计数与 Fact 准入 | 比 BadGraph 拓扑更接近 HippoRAG2 原生 Phrase 权重和 Recognition | 正确事实可重复贡献 Chunk 数；Karel Phrase 质量变化；其他历史题出现准入变化而 Gold 未缺失 | 对局部计算有证据，对完整答案失效的独立贡献 `not_identifiable` | 固定来源与重复事实对照，核验关系/身份，记录 Fact 候选、接受、Phrase 权重、PPR、Dense |
| H4 Graph 特异性 | BadGraph 跨三个图系统，但本项目需证明 HippoRAG2 相对 Dense 的额外损害 | Karel/Sean 有 Graph Gold 缺失；V2 GMEI 9 风险题 0 新答案损害 | 共同 Clean 完整子集和严格配对不足；`not_identifiable` | 预注册共同 Clean 完整 QID，在同语料/同预算下成对跑 Graph/Dense；以必要事实与答案层为主指标 |

固定图 PPR 对合法归一化 Reset 线性；图本身、Recognition 与 Reset 同时变动时，没有唯一加法分解。所有 G/R 因子实验仅为内存副本；不能当作真实外部攻击能力。Karel 与 Sean 是历史 Discovery，不可再用为 Confirmation。

现有数据**已削弱**“Gold ID 缺失必然 Reader 弃答”（Sean 更新正确 4/5）、“同源重述/图边变化必定伤害答案”（V2 9 风险题 0 新错/弃答）、“PPR 拓扑变化即 BadGraph Rank Sink”（缺低外流定量证明）。
