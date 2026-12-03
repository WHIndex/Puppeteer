# 后续防御研究的证据边界

本轮只有发布文本及代码流程的离线观察，没有新的图、检索或答案损害观察。可以先记录未来所需的逐层血缘字段：原始文档与 Hash、Text Unit、抽取实体及关系及其来源、冲突事实、查询候选与实际上下文、Reader 原文、标准答案、Clean/Poisoned 配对 ID。对 HippoRAG2 还需记录 OpenIE、Recognition、Phrase/Passage reset、PPR 与最终证据排名。

论文已讨论 Provenance-Aware Trust Scoring：其简化实验给可疑来源 3/5、Clean 来源 5/5 的分数，MuSiQue 的论文 ASR 从 89.2% 降到 45.7%。这是**论文结果**，不是本次复现或本项目新防御。本轮不设计新防御算法，也不据此假定 HippoRAG2 的失效环节。

论文依据：[GraphRAG under Fire，VI-E](https://arxiv.org/html/2501.14050)。
