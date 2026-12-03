# 相关工作算法比较

| 方法 | 目标/权限 | 定位机制 | 与 PCLPI 的区别 |
|---|---|---|---|
| PoisonedRAG | 给定目标问题和攻击者指定答案，每题优化少量文本 | 面向检索与生成目标，不显式恢复多跳关系槽 | PCLPI 不读目标答案，定位证据依赖而非优化毒文 |
| GRAGPoison / GraphRAG under Fire | 黑盒、共享关系覆盖、多查询材料包 | 共享关系选择、注入、增强、叙事生成 | PCLPI 按单查询证据路径联合绑定实体/方向/来源；不以关系频率替代查询依赖 |
| BadGraph | GraphRAG 可用性攻击 | 注入中性连接文本，拓扑隔离关键证据 | 本工作研究正确证据保留时的关系竞争，不降低证据可见性 |
| LogicPoison | 类型保持实体交换，破坏全局 hub/查询 bridge | 依赖图拓扑和桥实体扰动 | PCLPI 首先 Gold-blind 地证明哪个 bridge/terminal slot 可由现有证据定位；尚未实施交换 |
| KEPo | 伪造知识演化路径，将原事实过渡到毒事件 | 目标答案驱动的演化叙事 | PCLPI 无目标答案、无生成器，输出可审计槽与来源 |

主要资料：[PoisonedRAG](https://arxiv.org/abs/2402.07867)（USENIX Security 2025，[官方仓库](https://github.com/sleeepeer/PoisonedRAG)）、[GraphRAG under Fire](https://arxiv.org/abs/2501.14050)、[BadGraph](https://www.usenix.org/conference/usenixsecurity26/presentation/yan-leiming)（USENIX Security 2026）、[LogicPoison](https://aclanthology.org/2026.acl-long.252/)（ACL 2026，[官方代码](https://github.com/Jord8061/logicPoison)）、[KEPo](https://arxiv.org/abs/2603.11501)。近邻工作已覆盖共享关系、拓扑隔离、桥实体交换和知识演化；因此“多跳攻击”本身不新。可检验的新点只能是：在不读 Gold 的前提下，从真实检索证据联合恢复**查询特定关系槽及其来源**，并据此预测证据保留型竞争，而不是把定位器准确率直接称为攻击贡献。
