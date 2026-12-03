# 固定源码参数核查

`lightrag/operate.py:_get_node_data` 的 top_k=40 是实体向量命中上限；`_get_edge_data` 是关系向量命中上限，不等于最终Chunk数。
`_find_related_text_unit_from_entities`、`_find_related_text_unit_from_relations`先追踪图source_id。VECTOR对该候选池做query向量相似度选择。
`_vector_chunk_quota` 中 related_chunk_number=5 参与 `max(1,int(5*n/2))`，n是去重后非空归属组数量；不能解释为始终只有5个图候选。
`_get_vector_context` 使用chunk_top_k或top_k，本协议是5，mix/naive直接向量支路均受此限制。
`utils.py:process_chunks_unified` 无rerank时保留合并顺序，先Top5再token截断；mix的V/E/R轮流合并不能伪装成全局Dense排序。
实体/关系token预算6000/8000，total30000还需扣除上下文/提示等开销，不能解读为保证保留任意5块。主设置继承已修正的query复验。
`utils.py:EmbeddingFunc`默认supports_asymmetric=False会删除context；本轮用实际类正负对照验证显式True的必要性。正式NV调用仍需记录真实worker输入。
`pipeline.py`原生sanitize后按body自动doc-ID；`utils_pipeline.py:build_chunks_dict_from_chunking_result`按doc-ID及chunk_order_index组装chunk-ID。本轮原生分块，无ainsert。
`operate.py:extract_entities`初始抽取、单次gleaning和输入预算guard；`_handle_entity_relation_summary`/`_summarize_descriptions`负责必要的额外摘要，不能被归到免费合并。
逐函数位置与历史实测传导证据参见原运行 source_trace.md；本轮不重复做关系weight实验。完整当前源码文件哈希在source_hashes.json。
