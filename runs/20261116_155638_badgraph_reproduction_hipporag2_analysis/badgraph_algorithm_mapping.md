# BadGraph 与 HippoRAG2 模块映射

| BadGraph 阶段/机制 | 作者论文/工件证据 | HippoRAG2 原生对应 | 判断 |
|---|---|---|---|
| 目标问题→预测检索锚点 | 论文 §5.2、官方生成 notebook | `get_fact_scores` 与 `rerank_facts` 决定 Fact 候选及 Recognition；不是直接从问题抽固定实体种子 | 只能研究命中率，不能默认锚点即 Phrase Seed |
| Trap 的局部结构竞争 | §5.3 对 LightRAG/MS 的邻域排序 | 三元组生成 entity↔entity，passage↔entity 连接，另有 synonymy 边 | 图可变，但排序规则不同；直接适配未验证 |
| Confusion 的社区桥接 | §4.2、§5.3，MS 社区报告 | 原生 HippoRAG2 不以 Leiden 社区摘要选证据 | 不适用 |
| Rank Sink 的 PPR 概率流 | §4.3、§5.3，FastGraphRAG | `HippoRAG.py:1572-1610` 的 undirected weighted personalized PageRank | 数学家族相同；是否低外流子图真能影响原生 Top-5 未验证 |
| 中性关联文档→图/文本 | §5.4；官方固定样例 | OpenIE→事实/实体/Passage 边、同义边、Embedding | 正常外部更新路径存在，但实体与关系资格需核验 |
| Passage 选择及 Reader | §6.4：Top-20 Source Recall 与 QA F1 | HippoRAG2 PPR Passage Top-K、Dense 同题配对、Reader | 指标预算不同；不能直接比数值 |

**区别**：BadGraph 正式复现指作者系统与作者 1000 题实验；在 HippoRAG2 验证结构机制须用本系统原生索引、查询与双种子 Trace。后者本轮仅重读既有案例和离线反事实，没有新增攻击实验。
