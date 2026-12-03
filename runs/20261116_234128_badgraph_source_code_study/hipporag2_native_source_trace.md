# 本地 HippoRAG2 原生代码追踪

Git HEAD `d5c8329422e0a0b834a15874545cb6a74b4f9b26`，2026-11-16 只读 `git ls-remote origin HEAD` 核实官方 HEAD 为 `d5c8329422e0a0b834a15874545cb6a74b4f9b26`；**工作树中的 `src/hipporag/HippoRAG.py` 已修改**，不能把 Git HEAD 当作冻结实验实际源码的完整快照。官方 HEAD 该文件的 Git blob 为 `c836d03332af9b3303a62add859b247005847dc6`，本地实际内容 blob 为 `281cc121bbadea9c617728bd40acb714561310af`。关键当前源码、冻结配置和历史图均以 `source_hashes.json` 中的内容哈希为准。冻结 q4 B `effective_config.json`：LLM `gpt-4o-mini`、embedding `nvidia/NV-Embed-v2`、`linking_top_k=5`、`qa_top_k=5`、`damping=0.5`、`passage_node_weight=0.05`、`is_directed_graph=false`。本地默认值见 `src/hipporag/utils/config_utils.py:79,172–195`。

|阶段|代码位置与片段|输入→输出|可观测性|
|---|---|---|---|
|文档、OpenIE|`src/hipporag/HippoRAG.py:218–257` `index`；`src/hipporag/information_extraction/openie_openai.py:39–155` `ner`/`triple_extraction`/`openie`|文本→Chunk embedding、NER/三元组缓存|冻结 `added_openie_row.json`、索引缓存|
|事实实体边|`HippoRAG.py:729–775` `add_fact_edges`，`node_to_node_stats[(node_key,node_2_key)] += 1`；端点 `compute_mdhash_id(...,"entity-")`|三元组→Phrase 间有向键的计数|后续按无向图权解释|
|文档实体边|`HippoRAG.py:777–819` `add_passage_edges`，`node_to_node_stats[(chunk_key,node_key)] = 1.0`|抽取实体→Passage–Phrase 边|新增文档可连已有 Phrase|
|语义相似边|`HippoRAG.py:821–883` `add_synonymy_edges`，阈值取配置 `0.8`|实体向量 KNN→相似度加权边|新增实体也可影响旧邻域|
|图保存|`HippoRAG.py:1009–1089` `augment_graph`/`add_new_edges`/`save_igraph`|`node_to_node_stats`→原生 igraph|并行边可保留；实际图审计为准|
|查询事实候选|`HippoRAG.py:1290–1325` `get_fact_scores`，点积后 min–max；`:1522–1569` `rerank_facts`|查询编码+事实向量→前 5 个候选|Query-to-Fact 会随新增事实竞争|
|Recognition|`src/hipporag/rerank.py:17–125` `DSPyFilter`、`parse_filter`、`llm_call`、`rerank`|候选三元组+问题→接受事实|冻结 Native Trace 保存 accepted 集合|
|Phrase/Passage Reset|`HippoRAG.py:1407–1504` `graph_search_with_fact_entities`|接受事实相似度、来源数、Dense 分数→节点原始权重|两类权重相加后由 PRPACK 归一|
|PPR/排序|`HippoRAG.py:1572–1610` `run_ppr`，`directed=False, weights='weight'`|节点权重→全图 PPR→Passage 节点分数降序|冻结图重放误差 <5e-16|
|Top-K/Reader|`HippoRAG.py:430–433` 截检索结果；`:670–705` `qa` 使用 `qa_top_k`|Passage Top-5→Reader|历史固定 Reader 结果可复核|

**追加一篇文档时的实际改变**：新 Passage 节点、其 OpenIE 的事实/实体向量，实体端点关系计数、Passage–Phrase 连边以及可能的语义相似边；旧实体节点的 incident 总权重可能变化，因此即使旧边不删除，其转移概率也可变。若新事实有多个来源，`ent_node_to_chunk_ids` 支持数改变后还会改变 Phrase 原始种子；Dense Passage 新增候选并重新 min–max，归一化后全部 Reset 可变。是否真的发生必须看每个冻结更新的 OpenIE、Graph 与 Trace，不能只读计划文本推断。
