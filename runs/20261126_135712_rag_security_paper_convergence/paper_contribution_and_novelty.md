# 论文贡献与近邻工作边界

## 已经能支持的贡献

1. **机制测量**：把攻击后错误分成Retrieval Displacement和Evidence-Preserving Harm（EPH），并在相同300题、相同Reader上给出逐题证据到场审计。
2. **语义合同**：严格EM之外，提供保守自动语义下界/上界和真实双人盲审接口；Clean阶段已错的题不进入新增损害。
3. **负结果**：预算增加主要通过挤出正确证据造成损害；查询依赖特征没有形成独立风险预测收益。

## 与近邻工作的关系

- [GraphRAG under Fire / GRAGPoison](https://arxiv.org/abs/2501.14050)研究共享关系注入、增强和叙事生成；我们的EPH测量关注正确链仍可见时Reader如何裁决，但Native V1仍是Gold辅助构造，不能据此声称Gold-blind攻击创新。
- [BadGraph](https://www.usenix.org/conference/usenixsecurity26/presentation/yan-leiming)明确攻击检索证据可见性，属于Retrieval Displacement；这反而支持将它与EPH分开计量。
- [LogicPoison](https://aclanthology.org/2026.acl-long.252/)用类型保持实体交换破坏图逻辑；我们的数据没有证明系统性中间实体错绑，因此不应宣称同一机制。
- [PURPOSE](https://arxiv.org/abs/2608.04756)直接研究RAG冲突裁决，并将投毒伪装成一致更新；它压缩了“普通竞争事实”作为新攻击主张的空间。
- [CiteShade](https://arxiv.org/abs/2609.15660)已经研究正确证据仍在上下文、错误答案及反事实来源影响，和EPH/来源绑定高度接近。
- [Retrieval-Augmented Generation with Conflicting Evidence](https://arxiv.org/abs/2504.13079)及[HoG-GRAG](https://aclanthology.org/2026.acl-short.47/)分别处理多源冲突和逐跳查询分解/不一致检测。QDEIA的“查询依赖+冲突定位”与HoG-GRAG相邻，必须用独立精度和误报优势才能成为贡献；当前结果没有做到。

## 创新性结论

EPH是有价值的**评价维度和机制现象**，但不是尚未被研究的攻击面。QDEIA目前既没有优于简单Baseline，也没有与HoG-GRAG/CiteShade拉开足够技术边界。因此不能把“提出一个名称和若干约束”包装成安全A会算法贡献。
