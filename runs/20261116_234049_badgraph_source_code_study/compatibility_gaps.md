# 源码级兼容缺口

1. **计划到真实图**：作者 Notebook Cell 7/11 输出意图边与文本，但没有三个目标系统索引器；固定样例的 `eval_official_qa` 构建函数未发布。需要独立验证文本是否被 HippoRAG2 OpenIE 抽取为目标实体与关系。`not_released`。
2. **实体身份与边权**：作者关系 JSONL 和样例 `attack_graph.added_edges.weight` 不能直接映射到 `HippoRAG.py:729–883` 的三元组计数、Passage–Phrase 1.0 边与相似度边；原生图还有并行边，转移按 incident 权重和归一。`not_identifiable`。
3. **查询准入与种子**：作者 Cell 5 的锚点名称预测并非 HippoRAG2 `rerank.py:115–147` 的 Recognition 接受事实。后者可能改变 Phrase 种子，且 `graph_search_with_fact_entities:1484–1504` 给所有 Dense Passage 直接 teleport。若 Recognition 留空，`retrieve:418–420` 回退 Dense。`confirmed_from_hipporag2_source`。
4. **PPR 与输出**：FastGraphRAG 论文主配置 damping 0.85；本地为 0.5，最终只按 Passage PPR 取 Top-5。作者报告 Top-20 来源投影与 QA F1；预算、分母和输出节点不同。`confirmed_from_official_source` + `confirmed_from_hipporag2_source`。
5. **社区机制**：主工作流只为 GraphRAG 分配 bridge，HippoRAG2 查询不使用 Leiden 社区摘要。Resolution Limit 不可直接复用。`not_implemented`。

可直接研究的接口级问题是：在**已获授权的独立机制实验**中，固定文本后核对 OpenIE 真实边、Recognition 结果、两类 Reset、转移矩阵与 Passage 排名；本轮没有生成文本或执行该实验。系统名称不同本身不构成技术新颖性。
