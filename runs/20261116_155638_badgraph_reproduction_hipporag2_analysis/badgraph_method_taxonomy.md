# 三种结构机制的适用条件

来源：[论文第 4–5 节和附录 A](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)，以及作者工件 README。

| 机制 | 目标图算法 | 必要条件 | 可能作用位置 | HippoRAG2 对应性 |
|---|---|---|---|---|
| Structural Dominance | 局部邻域展开后按度数/结构重要性筛选实体、关系 | 目标系统实际将结构重要性带入 Top-K；可触及的查询锚点 | 实体/关系/来源候选竞争 | HippoRAG2 用 Fact 分数+Recognition 和 PPR Passage 排序，不能直接套用论文对 LightRAG/MS 的局部度数排序公式；只可作为一般结构竞争假设 |
| Resolution Limit | Leiden 模块度优化与社区摘要 | 实际社区划分和摘要阶段；桥接足以改变社区 | 社区报告中的事实被概括/遗漏 | 原生 HippoRAG2 无社区报告主流程，当前不适用 |
| Rank Sink | PPR/随机游走 | 可达、低外流子图；Reset 和 damping 固定时才能隔离图效应 | 概率质量分布及最终 Passage 排名 | 图传播形式相近，值得测试；HippoRAG2 还有 Recognition 与 Phrase/Passage 双 Reset，不能直接从 FastGraphRAG 结果外推 |

论文公式 (1)–(2) 将语义分数与结构重要性组合用于 **Paradigm I** 的排序分析；公式 (3)–(5) 是社区模块度合并；公式 (6)–(7) 是概率流/低外流近似。公式 (7) 的约 1/(1-c) 是说明性上界/近似，不等于 HippoRAG2 特定节点会达到同样增益。论文的 `Rank Sink` 已包括 PPR 拓扑研究，因此“PPR 受图结构影响”本身不是本项目新贡献。

固定图、固定传播矩阵 `P`、合法归一化 Reset `r` 下，PPR 满足 `π = (1-d)(I-dPᵀ)⁻¹r`；对 `r` 是线性的。真实外部更新同时改变 `P`、节点集合、Recognition、两类 Reset 和排序候选集，不能把最终名次差称为某一种线性贡献。
