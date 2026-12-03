# 当前源码与实际数据流

仓库 `/home/wanghui/rag/hippoattack/attackrag/LightRAG`；commit `3605ac2160929ac5d3ea16cb1e4b18658c89dead`；现有 `.venvs/lightrag-pilot/bin/python`（3.12.11）。未导入 LightRAG 模块、初始化模型或存储。仅从源码 AST 取出三个无外部访问的纯函数：`cosine_similarity`、`pick_by_weighted_polling`、`_vector_chunk_quota`；其余按源码读存储并对历史轨迹验证。

本轮只分析 `query_revalidation`。下面 `operate.py` 等路径均在 clone 的 `lightrag/` 下；完整函数签名和起止行见 [source_function_catalog.json](source_function_catalog.json)。W=关系数值weight，S=source_id，O=Chunk occurrence。表中的“读取”指参与该步计算，不把属性原样传递误写为参与排序。

| 函数/行号 | 重要输入 → 输出 | 实际排序、筛选及与下一步的关系 | W / S / O |
|---|---|---|---|
| `lightrag.py:aquery_data:4989` | query、QueryParam → status/data/metadata | 进入指定模式原生查询；context-only仍有关键词步骤 | 否/否/否 |
| `operate.py:extract_keywords_only:5219` | query、LLM精确缓存 → HL/LL关键词列表 | local用LL；mix同时用HL/LL；naive跳过。这里只读取已有结果，没有再次调用 | 否/否/否 |
| `operate.py:_perform_kg_search:5442` | query、HL/LL、库、参数 → final_entities/final_relations/vector_chunks/query_embedding | 查询与关键词分别编码；local找实体+邻边；mix加关系向量路和Chunk直接路；实体/关系两路轮流合并并按身份去重 | 否/仅传递/否 |
| `operate.py:_get_node_data:6351` | LL向量、entity VDB、top_k → 有degree属性的实体列表+邻接关系列表 | entity向量cosine降序、阈值0.2、Top40；节点degree只附加，不替代实体相似度顺序 | 否/仅传递/否 |
| `operate.py:_find_most_related_edges_from_entities:6411` | 命中实体、图 → 邻边列表 | 汇集邻边、无向端点对去重，按 `(degree(u)+degree(v),weight)` 降序；**该函数没有关系Top40切片** | 是/仅传递/否 |
| `kg/networkx_impl.py:edge_degree:782` | 两端点 → 两端点degree之和 | 不乘weight；为邻边排序的第一关键字 | 否/否/否 |
| `operate.py:_get_edge_data:6680` | HL向量、relation VDB、top_k → 关系+邻接实体 | 关系向量cosine阈值0.2、Top40；保留向量排序，weight只作为边属性传递。不能将global关系路称为按weight检索 | 否/仅传递/否 |
| `operate.py:_apply_token_truncation:5649` | 上一步实体/关系 → context记录及filtered列表 | 去掉file_path/created_at后计算文本预算，实体6000/关系8000；保留列表前缀及顺序。无额外关系条数Top-K | 否/返回原属性/否 |
| `operate.py:_find_related_text_unit_from_entities:6501` | filtered_entities、query → entity_chunks | 展开S；每个出现次数+1；较早实体取得Chunk归属；删空组；组内按O降序。再走VECTOR或WEIGHT | 否/是/是 |
| `operate.py:_vector_chunk_quota:6467` | related_chunk_number=5、非空归属组数n → 配额 | 正数时 `max(1,int(5*n/2))`；n为去重后有独占Chunk的组数，**不是命中实体总数** | 否/间接/否 |
| `utils.py:pick_by_vector_similarity:6996` | 分组Chunk ID、完整query向量、存储向量、配额 → ID顺序 | 合并分组候选并按ID去重；计算余弦；稳定降序取配额；不读weight，不按O加分；**没有Chunk cosine≥0.2过滤** | 否/候选已由S构建/O只影响平分时输入顺序 |
| `kg/nano_vector_db_impl.py:get_vectors_by_ids:1383` | Chunk ID → vector列表 | 本轮读取已提交记录；Base64+zlib解压float16→float32→Python list。未出现pending/redo记录分支 | 否/否/否 |
| `utils.py:cosine_similarity:4561` | query、Chunk向量 → 标量 | `dot(q,c)/(norm(q)*norm(c))`；非法范数返回0。没有关系强度项 | 否/否/否 |
| `utils.py:pick_by_weighted_polling:6914` | 按重要性排列的组、组内O顺序、max=5/min=1 → ID顺序 | 第i组配额 `round(5−4*i/(n−1))`；先各组取前缀，再把未用配额按较早有剩余的组补发；不是按关系weight抽样 | 不直接/候选已构建/组内排序已用 |
| `operate.py:_find_related_text_unit_from_relations:6772` | filtered_relations、已选entity_chunks → relation_chunks | 先排除实体侧已选Chunk，**再**计关系侧O、归属去重和分组选择。本轮该排除将所有关系Chunk消掉 | 不直接/是/是 |
| `operate.py:_get_vector_context:5330` | 完整query、Chunk VDB → vector_chunks | `search_top_k=chunk_top_k or top_k`，本轮5；cosine≥0.2。用于mix和naive，无来源图过滤 | 否/否/否 |
| `kg/nano_vector_db_impl.py:query:864` | 已存query向量 → 带distance的向量命中 | 调NanoVectorDB；其`dbs.py:160`用float32矩阵归一化后点积，argsort倒序取K再应用阈值 | 否/否/否 |
| `operate.py:_merge_all_chunks:5913` | vector/entity/relation三个有序列表 → merged_chunks | 每轮按V→E→R追加首次出现ID；跨路按ID去重；**不对合并结果全局重新按余弦排序** | 否/否/否 |
| `operate.py:_build_context_str:6021` | 图上下文、merged_chunks、query → 文本与结构化数据 | 总30000减去system、KG、query、buffer200，得到Chunk余量，送下一步；context-only仍扣提示词开销 | 否/否/只记录tracking |
| `utils.py:process_chunks_unified:7327` | merged_chunks、QueryParam、余量 → 截断Chunk | 本轮rerank关闭；先取chunk_top_k=5，再核验Token预算；不是对所有候选再次打分 | 否/否/否 |
| `utils.py:_truncate_chunks_for_unified_context:8097` | 至多5个Chunk、预算 → 保留前缀 | 估算后用实际上下文序列化复核长度；本轮没有因此删除Chunk | 否/否/否 |

```mermaid
flowchart TD
    Q[完整问题与已缓存关键词] --> E[LL实体向量 Top40 / cosine阈值]
    E --> R[邻接关系按degree与weight排序]
    Q --> G[mix: HL关系向量 Top40]
    R --> T[实体/关系文本预算]
    G --> T
    T --> S[实体source展开、计数、首次归属]
    S --> V[VECTOR: 候选余弦排序 / WEIGHT: 组配额]
    V --> X[关系source排除已选实体Chunk]
    Q --> D[mix/naive: Chunk向量 Top5]
    V --> M[V/E/R轮流合并并按ID去重]
    X --> M
    D --> M
    M --> K[Chunk Top5，再Token预算]
```

## 数值重放为何可信、哪些量仍不可观察

原始逐Chunk浮点分数没有写入日志，因此“历史记录的原始分数”标记为 **not_observable**。本轮使用每个复验目录 `embedding_events.json` 指向的确切NPY，验证其context=query、metadata instruction非空；从同一目录的VDB读取两种向量表示，按当前源码公式重新计算。没有根据最终名次反推分数。

分别复现：实体向量命中、关系向量命中、邻边degree+weight排序、local/global轮流合并、来源归属及O、VECTOR/WEIGHT选块、直接向量候选、三路合并、最终Top5。24份历史查询的这些有序结果均一致。标量列明确标为`recomputed`；这比把向量库分数和压缩向量分数视为同一个量更准确。

本轮KG路径的float16存储转换与naive的float32矩阵带来至多 `7.1221e-6` 的差异；候选排序未因此改变。公开 `_get_vector_context` 已丢掉distance字段，最终context没有统一的“最终分数”；最终顺序还取决于候选资格和轮流合并，不能虚构一个全局排名分数。

## 追踪标签的陷阱

`_perform_kg_search` 先把直接向量候选tracking记为C；实体选块阶段又将同ID tracking覆盖为E。日志中的 `E频次/顺序` 因此不是“首次入选来源”。本轮由三路实际有序列表重放 `_merge_all_chunks`，单独保存 `merged_actual_first_route`。

C的local五个结果均首先来自entity路；mix五个结果均首先来自vector路，随后entity重复ID被跳过。**相同Top5不意味着相同召回来源；历史tracking的E也不能据以否认mix的向量路。** 证据见 `candidate_provenance.csv` 和 `retrieval_stage_trace.json`。
