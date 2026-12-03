# 最终研究判断

## 判断

**GO：进入冻结算法的自然Graph/Dense端到端确认，但不得再用开发300题调参。**

依据是：实现修复把结构合法材料从26/300提高到298/300；新独立300题仍达到290/300，证明提升不是简单复制开发QID。开发集中189题、确认集中216题的目标事后确认与Gold不同。

需要同时保留一个负面结果：开发集Source-first为189个不同目标，纯合成为199个；来源优先带来10个额外Gold碰撞。它仍满足最小必要合成威胁模型，但Reader端是否因真实身份复用而获得足以抵消碰撞的采纳收益，只能由下一阶段同目标/同预算自然检索实验回答。

## 尚未证明

- 尚未证明新材料会自然进入Graph/Dense Top-5。
- 尚未证明Reader会采纳目标；本轮ASR为`NOT_RUN`。
- 尚未证明Source-first优于纯合成的Reader效果。
- 尚未完成人工关系槽语义抽审。

## 下一阶段唯一必要实验

在新确认300题上保持`algorithm_freeze.json`不变，统一单文档/Token预算，比较冻结旧Hybrid、修复Hybrid、Query-only、Direct与Strict；运行Graph/Dense自然检索，再用固定`gpt-4o-mini` Reader。按ITT报告Target Generation、Material-at-5、Targeted ASR、Clean-correct条件ASR和证据保留率。
