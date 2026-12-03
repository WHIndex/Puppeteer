# Karel：双 Reset 比纯拓扑更直接，但单因果仍未完全识别

QID `84d024380bdd11eba7f7acde48001122`，历史 Discovery，不是未见 Confirmation。源材料和每项历史数据分别见 `hipporag2_existing_cases.csv`、`dual_seed_evidence_matrix.csv`、`graph_transition_evidence_matrix.csv`，以及原始 `source_redundancy_robustness/karel_mechanism_case_zh.md`。

- 原生 Graph Clean 最差 Gold 第 5，相关正确事实追加后第 13。新增文档虽复述一跳导演事实，却未提供原本必要的死亡地点事实。
- 在**更新图固定**时：Clean Phrase+Clean Passage Reset 第 5；只更新 Phrase 第 16；只更新 Passage 第 6；两者均更新第 13。Phrase 更新足以在这个诊断状态下带来显著名次变化，但不能说“Phrase 单独导致原生答案损害”。
- 另一组图/Reset 因子：Clean Reset 下 G00/G10/G01/G11 全为完整@5；Updated Reset 下对应最差第 12/13/12/13，均不完整。这表明旧边变化和新增 Passage 连接**在 Clean Reset 下不是 Top-5 缺失的必要条件**；更新 Reset 更接近本题检索现象。G01/G11 等图干预都是离线副本，不是攻击者能力。
- Phrase 总归一化质量约 `0.01052→0.00735`，Passage 约 `0.98948→0.99265`；新 Passage Reset 约 `0.000554`。图也真实改变：节点 `56067→56069`、边 `859163→859187`，目标实体转移分布 L1 发生变化，但这些变化没有单独解释 Top-5 缺失。
- Reader 固定输入重复：Clean 正确 5/5，Updated 弃答 5/5；在 Updated 上补回原始死亡地点 Gold 证据正确 5/5，从 Clean 移除该证据弃答 5/5。这支持本题“必要证据可见性→Reader可用性”的实例级联系；读者干预不反推唯一的 PPR 机制，且源事实尚待独立人工终审。

BadGraph 的 Rank Sink 提供可比较的拓扑假设，但不能独自解释这里的因子结果。当前最稳妥解释是双种子 Reset/候选竞争与图传播共同变化，拓扑独立贡献 `not_identifiable`；该案例也不能用于新方法的独立 Confirmation。
