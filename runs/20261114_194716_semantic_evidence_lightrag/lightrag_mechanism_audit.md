# 当前 clone 的机制审计

审计对象：`/home/wanghui/rag/hippoattack/attackrag/LightRAG`，commit `3605ac2160929ac5d3ea16cb1e4b18658c89dead`。以下路径均相对于该 clone；不依赖网络最新版文档。没有修改核心源码。

## 索引

- `lightrag/lightrag.py:2394` 的 `ainsert` 执行原生入队和处理；实验没有使用 `ainsert_custom_kg`、自定义 ID 或文件路径。
- `lightrag/pipeline.py:1059` 起构造文档 ID。无 ID、无文件路径时按正文 MD5 构造；有文件路径时还有路径身份逻辑。入队阶段有批内内容去重和已有文档检查（1259、1315 附近）。`utils_pipeline.py:954,969` 的内容哈希还规范化 sidecar 标识和资源路径；这不是语义去重。
- `utils_pipeline.py:144` 的 `build_chunks_dict_from_chunking_result` 使用文档作用域中的 Chunk ID；本轮为 `doc-…-chunk-000`。不是全库共享的 Chunk 正文哈希。不同正文被接收为不同文档后，不能假设相同事实会自动折叠成同一 Chunk。
- `operate.py:3993` 的 `extract_entities` 实际调用抽取 LLM；本轮文本格式抽取，初次抽取和最多一次 gleaning。`_process_extraction_result`（1544）解析真实响应；关系记录初始权重 1（799 附近）。原始请求、响应及解析结果全部保留。
- `_merge_nodes_then_upsert`（2470）按归一化实体名称合并描述和来源。`_merge_edges_then_upsert`（2823）在 NetworkX 无向图上按实体对聚合；这不是完整的带谓词、年份的事实身份键。同名实体和同端点不同谓词均可能共享记录。
- `operate.py:3000–3045`：只累计尚未在已有边 `source_id` 中的新增来源权重，且权重至少为保留的真实来源数。重复处理同一个 Chunk 不应该再次加权；不同 Chunk 的同源改写仍会增加来源支持。若同一 Chunk 对相同端点产生多个关系记录，不能先验认定 weight 严格等于来源数，要看实际输出。
- `entity_chunks`、`relation_chunks` KV 保存完整来源追踪；图的 `source_id` 为 `<SEP>` 分隔列表。图上来源默认上限 200，本轮固定 KEEP（保留较早来源）。它表示 Chunk 来源，不表示经过独立核验的发布者数。
- 描述字符串先合并/去重；达到摘要触发条件才调用摘要 LLM，本轮固定 `force_llm_summary_on_merge=8`。每篇完成后 flush 实体、关系、Chunk 向量并保存图与 KV。图中名字/描述变化会改变实体和关系向量，不能将此效应误认为单独的关系 weight 效应。

## 查询

- `base.py:90` 的 `QueryParam` 支持 local/global/hybrid/mix/naive。主实验预先选 local、辅助 mix、内部无 KG 对照 naive。global/hybrid 的代码路径可用，但本轮没有运行它们，不声称实测通过。
- `lightrag.py:4989` 的 `aquery_data` 返回结构化检索结果；`only_need_context=True` 跳过最终答案生成。`operate.py:5219` 的 `extract_keywords_only` 仍可能调用 LLM；实验使用真实关键词响应及精确缓存，不把 context-only 等同于全程无 LLM。
- `utils.py:635` 的 `EmbeddingFunc` 还有一个关键适配开关：`supports_asymmetric` 默认为 False，`__call__` 会移除 context 参数（795附近）。NV 的查询指令因此必须显式设置 `supports_asymmetric=True` 才能传递。首轮实验适配器遗漏此项，已保留偏差记录并用 `query_revalidation/` 对全部索引重新查询；最终统计只采用指令已核验的复验结果。文档侧指令一直为空，原生索引无需重建。
- local：`_get_node_data`（6351）对低层关键词进行实体向量检索；`_find_most_related_edges_from_entities`（6411）找邻接边，按 `(端点度数相关的 rank, weight)` 降序排序。不是仅按 weight 全图排序。
- global：`_get_edge_data`（6680）对高层关键词进行关系向量检索，再取关联实体；当前代码没有调用社区摘要来代替该关系向量路径。
- `_perform_kg_search`（5442）：hybrid 合并 local/global；mix 额外加入直接 Chunk 向量候选。都不是 HippoRAG 的 PPR。
- `_apply_token_truncation`（5649）先应用实体/关系预算，再按实际保留下来的顺序交给来源 Chunk 选择（5790 附近）。实体/关系排名与最终 Chunk 排名不能混为一谈。
- `_find_related_text_unit_from_entities`（6501）统计来源 Chunk 在命中实体中的 occurrence，先出现的实体取得重复 Chunk 的归属；关系侧函数（6772）会排除已被实体侧选中的 Chunk。
- 默认 `kg_chunk_pick_method=VECTOR`。本轮 `related_chunk_number=5`。VECTOR 用查询向量对关联 Chunk 重新打分，配额为 `max(1, int(related_chunk_number * 有来源的组数 / 2))`（6467）。`utils.py:6996` 为实际向量选择实现。occurrence 不是 VECTOR 的最终排序分数。
- WEIGHT 为另一种策略：`utils.py:6914` 按实体/关系组顺序分配递减配额，组内受 occurrence 排序影响。VECTOR 缺少向量或失败时可能退回 WEIGHT（6603、6897 附近）；本轮需逐日志检查，策略诊断单列，不能混合汇总。
- `_merge_all_chunks`（5913）按 vector/entity/relation 三路轮流取候选并按 Chunk ID 去重；不同 Chunk 的同源事实不会因此语义去重。
- `_build_context_str`（6021）扣除图文本、提示词、查询及缓冲预算；`utils.process_chunks_unified`（7327）先可选 rerank，再 `chunk_top_k` 截断（7393），最后 Token 截断。本轮 rerank 关闭、Chunk Top-K=5、总预算30000、实体6000、关系8000。
- `naive_query`（7003）直接查询 Chunk 向量库，不使用 KG 和关键词 LLM；依然有相似度阈值、Top-K 和上下文预算。它是当前 LightRAG 的内部向量检索对照，不是直接复刻历史 HippoRAG Dense 实现。其提示词预算开销也与 KG 模式不同。

## 与此前 HippoRAG 2 的对照

HippoRAG 依据本地 `src/hipporag/HippoRAG.py` 的 `add_fact_edges`、`graph_search_with_fact_entities`、`run_ppr`，以及旧研究报告。下表只比较机制，不比较不同规模语料的原始排名。

| 机制 | 旧版 HippoRAG 2 | 当前 LightRAG |
|---|---|---|
| 图构建 | 实体事实边、同义边及 Passage 关联 | 归一化实体和无向实体对关系；来源保存在属性/KV |
| 相同事实聚合 | 事实表示与实体关联，Passage 仍独立 | 相同端点关系合并；不同 Chunk 增加来源和权重 |
| 支持次数影响 | 需结合双种子 reset 与 PPR | 邻接边排序可用 weight，来源列表参与候选选择 |
| 文档独立计权 | Passage reset 是明确机制 | 没有 Passage reset；独立 Chunk 可重复贡献关系支持及候选 |
| 图检索 | 个性化 PageRank | 关键词向量检索、邻接查询及局部合并，无 PPR |
| 文本选择 | Passage PPR 排名 | VECTOR 或 WEIGHT 选择关联 Chunk；mix 加向量路 |
| 重复处理 | 历史条件保留多个 Passage | 内置精确文档去重、Chunk ID 去重；不提供同源事实自动判重 |
| 最终截断 | Passage Top-K | 实体/关系预算 + Chunk Top-K + 剩余 Token 预算 |

仅观察到 weight 增加不足以证明损害；需看相同问题的 native local/mix/naive 和独立 counterfactual 结果。
