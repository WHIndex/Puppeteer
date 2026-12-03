# 创新性评估

PCLPI 的独立计算问题是 Gold-blind、query-conditioned、provenance-bearing relation-slot localization。它不是 PoisonedRAG 的每题目标文本优化，也不是 GRAGPoison 的共享关系频率选择。DEV60 从 0.3 提升到 0.6，证明联合依赖约束包含有用信息；去掉 cross-hop 降到 0.06666666666666667，去掉 joint binding 降到 0.5666666666666667。

但创新性尚未充分：规则模板只在 2Wiki DEV 验证，no-provenance 的裸槽准确率反而为 0.6166666666666667，高于 full 的 0.6，说明来源门目前贡献的是可审计性和选择性，而非裸准确率。没有 confirmation240、跨数据集、不同检索器或端到端影响预测，不能宣称已形成安全 A 会攻击算法。
