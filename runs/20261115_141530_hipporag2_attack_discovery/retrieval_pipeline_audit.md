# 本地 HippoRAG2 原生检索链路审计

源码版本与文件哈希见 `source_commit_manifest.json`。本轮只运行本地 `src/hipporag/HippoRAG.py`，不以论文流程图代替代码。

1. `get_query_embeddings` (`HippoRAG.py:1254`) 用 NV-Embed-v2 分别以 `query_to_fact` 和 `query_to_passage` 指令生成两个查询向量。原生 Clean 复验重新编码冻结问题，保存 `clean_query_embeddings.npz`。
2. `get_fact_scores` (`HippoRAG.py:1290`) 对事实向量点积并做 min-max 归一化。`rerank_facts` (`HippoRAG.py:1522`) 取前 `linking_top_k=5` 个事实，交给 `DSPyFilter` (`rerank.py`) 的 LLM Recognition。筛选为空时核心会退回 Dense，本轮 Observer 对其明确标记；精确缓存缺失先停止，经独立预算账本允许后才请求 API。回退不计为 PPR Graph。
3. `graph_search_with_fact_entities` (`HippoRAG.py:1407`) 从被接受事实的 subject/object 构造 Phrase 权重，按该 Phrase 的支持文档数及出现次数归一化，保留最高的 5 个 Phrase；从同一 Passage 向量计算 Dense 得分，min-max 归一化后乘 `passage_node_weight=0.05`，形成 Passage 权重。二者相加得到 reset。实际权重未经归一到总和 1；igraph PPR 接口在内部处理 reset。
4. `run_ppr` (`HippoRAG.py:1572`) 用 `igraph.personalized_pagerank`，`damping=0.5`、`directed=False`、图边 `weight`、`implementation='prpack'`。最终仅以 Passage 节点的 PPR 得分排序；Dense 在同一语料与同一查询 Passage 向量上独立计算。
5. `prepare_retrieval_objects` (`HippoRAG.py:1150`) 加载原始图、三类向量、OpenIE 与节点映射，并重建 Phrase 的支持文档计数。原始索引含 6119 个 Passage 节点；图 SHA 与后来的独立 Clean 重建不同，跨版本排名不能直接配对。

Observer 用 wrapper 调用原始方法一次，记录候选事实、Recognition 缓存命中、入选事实、非零 reset、完整 Passage PPR 排名与 Dense 排名。若核心采用 Dense 回退，记录回退原因且 PPR 字段为空。`observer_validation.json` 将检查 Observer 的 Top-10 是否等于原生 `retrieve` 返回值，并比较冻结问题的历史 Top-5。该比较属于版本与观察器验证，历史 QA 文件不提供完整 @10 排名。

当前可直接观察的是 PPR 后 Passage 得分；Phrase 节点的完整 PPR 分数若需计算，必须在不改索引的诊断副本中另行执行同参数 PPR，并与原生 Passage 得分逐项核对。不能凭 reset 大小推断 Phrase 的 PPR 分数。

## 实测到的预载图追加问题

在独立副本中，直接将 1 篇文档传给预载图的 `index()` 后，图从 859,163 条边增至 1,648,775 条边，新增节点只有 1 个。原因可由 `index()` 先重建所有原文档的 `node_to_node_stats`，`add_new_edges()` 再把统计中的旧边直接 `add_edges()` 到已载入图解释；没有按旧边去重。该试运行保存在 `native_append/unrelated_true`，不能与历史 Clean 比较。后续 `matched_rebuild_protocol.json` 已在配对条件结果前冻结：每一组从相同 OpenIE、Embedding 资产和空图开始，用未改动的本地 `index()` 一次建图。独立重建的 Clean 和追加组相互配对，原始索引与历史结果保持不变。
