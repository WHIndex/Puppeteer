# 跨系统机制适用性

MS-GraphRAG 的社区 Resolution Limit、LightRAG 的实体关系候选排序与 FastGraphRAG 的 PPR Rank Sink 对应不同组件；不能把 FastGraphRAG 的陷阱解释贴到所有系统。HippoRAG2 原生检索含 Recognition、来源计数 Phrase 权重、Dense Passage Reset 和无向加权 PPR，故 Rank Sink **在数学上有可讨论的传播路径**；但作者固定样例没有可重放的攻击后原生图，本地 33 条单文档更新未形成预定义血缘集合的低外流结构。

来源文本/节点类型也不同：作者工件的 `entities`/`relationships` JSONL 是预抽取记录，HippoRAG2 用 OpenIE 实体端点、Passage 节点及语义相似边；同名实体并不意味着同一个图节点或同样权重。作者 2Wiki 主预算每题 30 文档与本地 1 文档不可作效果率比较，Top-20 Source Recall 与 Top-5 Gold/事实可见性也不可直接相减。`cross_system_evidence_matrix.csv` 分别列出实现、结构前提与未测试部分。
