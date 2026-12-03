# HippoRAG2 原生检索实现核验

本报告解释当前项目源码及已有运行适配器。本次没有实例化 HippoRAG、加载模型、重算 PPR 或修改参数。所有行号由 Python AST 实际读取，文件 SHA256 见 `ppr_pipeline_code_locations.csv` 和 `source_manifest.jsonl`。

## 数据结构与实际调用链

```mermaid
flowchart LR
 Q[问题文本] --> F[query_to_fact 编码与全事实打分]
 F --> K[候选事实 Top-5]
 K --> R[Recognition 筛选并映射到候选]
 R --> E[非空：事实端点 Phrase reset]
 R --> Z[空：原生 Dense fallback]
 Q --> D[query_to_passage 编码与全部文档打分]
 D --> P[Passage reset]
 E --> M[两类 reset 相加并归一化]
 P --> M
 M --> G[加权无向图 PPR]
 G --> T[提取 Passage 节点排序]
 T --> A[前5篇进入 Reader]
 Z --> A
 D --> I[独立 Dense：仅按余弦排序]
 I --> A
```

|环节|实际入口与位置|输入与输出|
|---|---|---|
|总入口|[retrieve](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:363)|`List[str]` → `QuerySolution(question, docs, doc_scores)`；num_to_retrieve 仅截断输出|
|查询编码|[get_query_embeddings](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1254)|分别保存 `query_to_embedding['triple'/'passage'][question]`；两种 instruction 不同，均请求 norm=True|
|事实打分|[get_fact_scores](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1290)|全部 `fact_embeddings @ query_embedding.T` → 全局 min-max 得分数组|
|候选与筛选|[rerank_facts](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1522)|事实向量 Top linking_top_k → 三元组列表、被接受下标与三元组、before/after 日志|
|Dense|[dense_passage_retrieval](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1330)|全部 Passage 向量点积、min-max、argsort 逆序|
|Phrase预算|[get_top_k_weights](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1368)|保留 top linking_top_k Phrase，其他所有节点 Phrase 权重置零|
|双种子|[graph_search_with_fact_entities](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1407)|事实分数、接受事实、端点来源计数、全部文档得分 → 节点 reset|
|PPR与文档排名|[run_ppr](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1572)|节点 reset → igraph PRPACK → 仅提取 passage_node_idxs 分数 → 降序|

## 实际参数

Pilot B 保存的 config：NV-Embed-v2，Reader/LLM 请求名 **gpt-4o-mini**，linking_top_k=5，passage_node_weight=0.05，damping=0.5，qa_top_k=5，retrieval_top_k=10。
V12.6/V13/V17 适配器显式设置 retrieval_top_k=30，其余上述检索参数相同。它们输出 Top-30 候选，但原生 Reader 始终使用前5篇。
Collector 使用同样的 linking/weight/damping，检索导出完整排名，历史执行为 CPU 本地 NV 编码，不能当成新 GPU 复验。
模型原始回复中的 `gpt-4o-mini-2024-07-18` 是实际服务端版本元数据，不是把请求模型名加后缀。

## 计算公式及解释边界

令 `m(x)=(x-min(x))/(max(x)-min(x))`；范围为0时实际实现返回全1数组（`misc_utils.py:104`）。
事实得分 `s_f=m(<E_fact(f),E_query_fact(q)>)`。候选只取5条；因此存在候选层预算和后续 Phrase 层预算两个不同截断。

Recognition 在 `src/hipporag/rerank.py:108` 调用 LLM 后，把生成三元组通过 `difflib.get_close_matches(..., cutoff=0.0)` 映射到已有候选，再截断5条。**接受集合是模型响应经过近似字符串映射的结果，不是来源真实性认证。** 保存的接受记录不能当作模型的内部推理理由。

对接受事实集合 A 中出现的端点 v，`df(v)=len(ent_node_to_chunk_ids[v])`，`n_v` 为接受事实端点出现次数：

`u_v = (1/n_v) * Σ[f∈A, v∈endpoints(f)] s_f / max(1,df(v))`。

这里 `max(1,df)` 是对实际“计数>0才除”的等价写法。然后按 linking_score_map 选5个 Phrase，其余置零。
注意源代码 `phrases_and_ids` 是集合，近似并列排序可能依赖迭代顺序；不能只凭相同参数保证每个边界节点位级一致。

Passage 原始分数 `d_p=m(<E_passage(p),E_query_passage(q)>)`；代码在组合前再次 min-max（非退化范围通常不改变结果），`w_p=0.05*d_p`。
**所有 Passage 都参与，不是仅 Dense Top-5/30。** `linking_score_map` 最后仅保留30项只是记录限制，并不裁掉 PPR 中其他 Passage reset。
两类节点的原始权重相加：`z=u+w`，清理 NaN/负值后由 PPR 使用归一化 `r=z/Σz`。**0.05不是5%的概率配比**；实际总体质量还取决于文档数及全部相关性分布。

设加权无向转移矩阵 T 对每行按节点带权度归一化，则稳态满足
`π=(1-d)r+d*Tᵀπ`（零度节点的处理按 igraph/PRPACK 定义）。当前 `d=0.5`，传播/续走概率0.5，重启概率0.5。
PPR 对整个 Phrase+Passage 图求稳态后，仅取 Passage 节点分数排序。PPR 分数与 Dense 余弦不是相同尺度；本审计不跨尺度相减。

## 图表示与知识更新

`add_fact_edges:729` 从当前 OpenIE 主客体端点累计连接计数；`add_passage_edges:777` 把文档连到其中的实体，weight=1；`add_synonymy_edges:821` 根据实体向量相似度连边，阈值0.8，检索 topk=2047，循环另有 `num_nns>100` 截止条件。代码对全部 entity keys 做 KNN，不能把注释中的“只处理新增节点”当作实际实现。
图主要有 `entity-<hash>` 和 `chunk-<hash>` 两类节点，事实向量本身不是 PPR 的第三类节点。图边只记录 weight，**不能单凭端点连边推断谓词、方向、否定、时态或某条事实的来源**。底层配置和 PPR 均使用无向图；名字中的 `unidirectional` 不能替代实际 `directed=False`。
新增文档可能改变事实池及其 min-max范围、候选5条、Recognition接受集合、实体来源计数、Phrase预算、Passage reset总体归一化、新旧节点连接和稳态排名。当前历史私有更新由原生建图使用缓存重建，不是手工加边。

## 原生回退与独立 Dense 的区别

`retrieve:416` 发现接受事实为空时回退 Dense。原生 `rerank_facts` 异常也会返回空列表；实验包装器拒绝带 `error` 的记录，但 `DSPyFilter.rerank` 内部还会捕获解析/调用异常并生成空接受集合，外层不必然能区分全部内部失败。因此回退记录必须结合原始 Recognition 响应解释，不能一概称“干净的模型拒绝”。
独立 Dense runner 单独调用 query_to_passage 编码并计算 `float32 passage_matrix @ query_vector`，完全不调用 Graph 或 PPR；保存原始余弦和完整顺序。Collector 历史 Dense 是原生 dense_passage_retrieval 导出的独立排名，分数为 min-max，不应与后续 MuSiQue raw cosine混用。

## 0/0 警告

`phrase_weights /= number_of_occurs` 在没有事实端点的节点可能出现0/0。实际 linking_top_k=5时，随后 `get_top_k_weights` 将所有未入选节点（含 Passage 节点）的 Phrase 权重清零，再与 Passage权重相加。不能仅凭0/0警告断言 Passage reset被抹掉。
`run_ppr` 清理 NaN和负值，但不会自动清理正Inf；后续实验包装器另行检查有限性。本审计实际逐值核验保存的reset与PPR分数；历史未保存 raw_nonfinite_count 的Pilot B不补记0。

## 缓存与复现

`embedding_store.insert_strings:63` 按内容MD5追加缺失项，不按当前OpenIE删除历史Fact。`prepare_retrieval_objects:1150` 加载全Fact向量池；打分没有用当前来源表预先过滤。
Pilot B 已有审计记录195,233条事实向量中66,240条无当前精确三元组：57,956未绑定来源、8,161历史来源记录、116空格差异、5原文等价、2归因/范围丢失。未知不等于虚假；三道严格目标实际被接受的差异事实有可追溯等价来源。五条件共用旧缓存支持配对一致性，但并不保证所有旧事实有效。
早期 `CacheOpenAI` 以messages/model/seed/temperature形成键，不包括所有生成参数；后续task ledger使用完整请求Hash。相同模型名称不等于相同权重修订、提示、响应版本或采样。Graph config、OpenIE、Fact/Entity/Passage文件Hash、query向量Hash和Reader请求Hash应一起保存。
本审计只读取索引元数据与历史向量一致性核验记录，**没有重新逐字节读取多GB向量或加载图**；见 `index_metadata_audit.json`。原文件SHA已记录，不把这次元数据检查夸大成新索引复验。
