# 本地 PPR 的数学和工程细节

`HippoRAG.py:1444–1482`：对 Recognition 接受事实的 subject/object，先取 Query-to-Fact min–max 相似度，若实体有来源 Chunk 则除以 `len(ent_node_to_chunk_ids[phrase_key])`，再按该 Phrase 出现次数平均，保留最多 `linking_top_k=5` 个。`HippoRAG.py:1484–1504`：Dense Passage 全库分数排序后 min–max，每篇乘 `passage_node_weight=0.05`；`node_weights=phrase_weights+passage_weights`。**0.05 是原始权重系数，不是归一化后的总 Passage teleport 概率。**

`HippoRAG.py:1572–1610`：igraph PRPACK `personalized_pagerank(reset=node_weights,damping=0.5,directed=False,weights='weight')`；实际图包含无向加权并行边，非悬挂节点 `P(i→j)=Σ_{e:i↔j}weight(e)/Σ_{e incident i}weight(e)`。`π=0.5r+0.5Pᵀπ`，其中 r 为全节点权重归一化。Clean 图有六个零度 Passage；本地重放确认 PRPACK 将这些节点的随机游走质量按**该查询 r** 回注，所以跨 r 比较时不能把含悬挂行的 P 视为严格固定。PPR 在所有节点上算，最终只提取 `passage_node_idxs` 排序并送 Top-5。

上一轮 `flow_audit.py:65–78` 与 `native_graph_flow_diagnostics.csv` 用真实 Clean/Updated 图恢复了行转移和查询 Reset；`flow_validation.json` 33 条件、396 集合阶段行、Gold PPR 最大误差 `4.94e-16`。预定义新增文档一跳集合外流 min/median/max `0.313958/0.688426/0.851746`。这些诊断是已有**单文档更新**的图，不是作者完整 BadGraph 图。FastGraphRAG 论文 PPR damping 0.85，种子与节点类型、边权、最终来源投影也不等同。两套系统都用“PPR”一词，不足以迁移效果大小。
