# HippoRAG2 原生检索链审计

1. OpenIE：`src/hipporag/HippoRAG.py:238-258` 保存 NER/三元组；`openie_openai.py:50-120` 调 LLM。核心图节点由三元组主宾语形成，见 `HippoRAG.py:729-818`。
2. 图边：`HippoRAG.py:729-818` 建事实与 Passage 边；`HippoRAG.py:821-925` 建近义边。相似连接不等于身份相同，须核查实际节点/边与来源。
3. Query-to-Fact：`HippoRAG.py:1291-1324` 查询向量与事实向量打分；`HippoRAG.py:1522-1567` 选候选后通过 rerank/Recognition 筛选。已保存 Trace 的 `candidates` 与 `accepted_facts` 分开记录。
4. Phrase：`HippoRAG.py:1437-1487` 从接受事实的主宾语取节点，按支持 Chunk 数分摊原始权重，并在 `get_top_k_weights` 限制 Phrase 数。
5. Passage：`HippoRAG.py:1327-1368,1488-1501` Dense Passage 得分以权重 0.05 写入 Reset；Phrase/Passage 合并后由 `run_ppr` 归一化。
6. PPR：`HippoRAG.py:1501-1519,1572-1610` 在图上运行 personalized PageRank，再按 Passage 节点分数排序。原生 Trace 的 `reset_nonzero`、`gold_ppr` 和 Top-5 可核验各阶段；发生 Dense fallback 时 `gold_ppr=null`，不能填零。
