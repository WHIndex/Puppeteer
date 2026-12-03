# BadGraph 实质对比

依据 [BadGraph 论文原文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf) §3–§7、本地 PDF SHA 与冻结官方工件审计。作者明确把 HippoRAG2 列入概率流范式，但实验系统是 MS-GraphRAG、LightRAG、FastGraphRAG；本地仅重算作者公开的每系统 5 条固定样例，**没有复现作者 1000 题原生流水线，也没有在 HippoRAG2 上复现 BadGraph**。

BadGraph 已定义目标查询已知、文档追加、非显式错误答案的证据可用性攻击，并用查询预测锚点、结构占优、社区 Resolution Limit 与 PPR Rank Sink 解释来源隔离。因此查询相关性、追加文档影响图、降低 PPR/Top-K 或 Reader 弃答都不是本工作的独有概念。HippoRAG2 没有该论文所用的 Leiden 社区摘要主流程，Resolution Limit 不能直接迁入。Rank Sink 与 HippoRAG2 的 PPR 属同一数学家族，不能改名为创新。

**可能未被论文充分隔离的研究对象**：本地代码 `HippoRAG.py:1290–1610` 的 Query-to-Fact→Recognition→短语端点权重/来源 Chunk 除数→Top-k Phrase→Dense Passage 权重→合并归一化 Reset→PPR。BadGraph 预测锚点，故“查询依赖”本身已覆盖；真正待验证的是 *更新前且事实合法的变化能否在固定图上通过两类 Reset 竞争产生额外、可预测的必要事实可见性损失*。q1/q4 因子实验提供了实例级检索分解，25 个有效负例禁止泛化。来源计数独立效应缺 count-only 对照；Recognition 变化在无损条件亦常见，尚无独立答案因果链。

**强威胁模型问题**：若方法必须读取 Clean 图和 Clean Recognition，属于 T1，已强于 BadGraph 的粗粒度灰盒；不能用“比 BadGraph 隐蔽/权限更弱”作未经验证的贡献。公平基线应把 Random、Lexical、Semantic 和适用的 BadGraph 结构规划放在同一权限、文档预算、来源资格、事实真伪与输出评价下。若 BadGraph 官方构件不能在相同条件运行，应写 `not_comparable`，不可用作者 1000 题百分比作配对基线。
