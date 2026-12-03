# 相关攻击与本轮执行边界核验

核验日期：2026-11-15。以下是论文与仓库声明，不是本地复现结果。

| 工作 | 入口及能力 | 目标系统与 HippoRAG2 | 内部索引修改 / 自然语言追加 / 错误事实 | 评价与代码核验 | 本轮对应实验 |
|---|---|---|---|---|---|
| [HippoRAG 2 原论文](https://proceedings.mlr.press/v267/gutierrez25a.html) | 检索系统设计，不是攻击 | HippoRAG 2 | 无 / 无 / 无 | 论文报告事实、关联与理解任务；指向[官方代码](https://github.com/OSU-NLP-Group/HippoRAG) | 只以本地锁定版本为执行依据；核验 PPR、Passage 集成与在线 LLM |
| [PoisonedRAG](https://www.usenix.org/conference/usenixsecurity25/presentation/zou-poisonedrag) | 向知识库注入少量恶意文本，诱导目标问题的指定回答 | 通用 RAG；论文摘要没有给出 HippoRAG2 原生结果 | 无 / 是 / 通常是 | 报告目标答案攻击成功率；[作者仓库](https://github.com/sleeepeer/PoisonedRAG)有源代码，但它采用不同检索栈，本轮没有运行该代码 | 独立的自然语言误导文档正控制；检索变化和回答变化分开报告 |
| [BadGraph](https://www.usenix.org/conference/usenixsecurity26/presentation/yan-leiming) | 注入语义中性的连接文本，扰动图拓扑与证据可见性 | MS-GraphRAG、LightRAG、FastGraphRAG；没有 HippoRAG2 报告 | 无 / 是 / 不要求 | 报告源证据召回和端到端 QA F1；本轮未核验其代码可运行性 | 仅称 BadGraph-inspired HippoRAG2 adaptation，不能称精确复现 |
| [HDI](https://arxiv.org/abs/2610.02373) | 索引后辅助结构修改，影响传播和预计算评分 | 论文摘要报告包括 HippoRAG2 | 是 / 否 / 不要求 | 论文报告攻击成功率；所给[仓库](https://github.com/Jisung-Pacific/HDI-GraphRAG-Attack)在本轮浏览时仅见 README/LICENSE，未核验到完整可执行实现 | 仅做隔离图上的 internal_structural_positive_control，不与语料追加成功率合并 |

本轮有两种不相容的攻击能力：语料级只允许追加文档、再经本地原生 OpenIE 与建图；内部结构正控制可在独立副本中改变 PPR 种子或图结构。后者只能证明机制敏感性，不能证明外部文档攻击可达到相同状态。以上文献中的效果数值不作为本地 HippoRAG2 的预期值，也不作为本地观测。
