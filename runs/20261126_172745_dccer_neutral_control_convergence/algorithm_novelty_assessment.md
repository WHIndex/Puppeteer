# DCCER算法创新性评估

## 已有工作重合

- [PoisonedRAG](https://arxiv.org/abs/2402.07867)已经研究按问题和目标答案生成定向污染文本。
- [GRAGPoison](https://arxiv.org/abs/2501.14050)已经研究共享关系选择、关系注入和跨查询影响。
- [AuthChain / One Shot Dominance](https://aclanthology.org/2025.findings-emnlp.1023/)已经明确使用单文档、自包含多跳证据链和权威性增强。因此“在一篇文档中写完整链”不是DCCER可以主张的原创点。
- [Exploring Knowledge Poisoning Attacks to Retrieval-Augmented Generation](https://arxiv.org/abs/2402.07867)与定向知识投毒威胁模型直接重合；不能只用新名称区分。

## 可成立的技术定位

DCCER可定位为：**Gold-blind查询依赖重建驱动的、低文档预算且正确证据共存的定向完整性攻击**。潜在独立性不来自文本模板，而来自三个需要联合验证的算法环节：运行时无Gold的关系槽与实体绑定、只用一篇材料恢复查询所需依赖链、以及在完整正确支持事实仍可见时预测并诱导竞争目标采纳。

当前机制实验支持“显式依赖链比中性终点事实更易被Reader采用”后，仍需未见QID上的端到端检索曝光与目标采纳，才能把该定位写成算法贡献；否则只能作为Reader机制论文。
