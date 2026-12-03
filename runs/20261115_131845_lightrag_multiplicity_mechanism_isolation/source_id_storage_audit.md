# LightRAG `source_id` 存储及检索路径审计

固定 commit `3605ac2160929ac5d3ea16cb1e4b18658c89dead`。图在 `graph_chunk_entity_relation.graphml` 节点和边属性 `source_id`；完整来源列表还在 `kv_store_entity_chunks.json` / `kv_store_relation_chunks.json`；实体与关系向量记录也携带 `source_id` 元数据。只改 GraphML 会造成跨存储不一致。

`operate.py` 的 `_perform_kg_search` 通过实体/关系向量检索、图节点读取建立候选；`_find_related_text_unit_from_entities`（6501 起）直接拆分实体 `source_id`；`_find_related_text_unit_from_relations`（6772 起）拆分关系 `source_id`；`pick_by_vector_similarity`（`utils.py` 6996 起）按已有 Chunk 向量与查询向量排序；`_merge_all_chunks`（5913 起）按 Vector/Entity/Relation 交错合并；`process_chunks_unified` 再截断。关键词来自 `extract_keywords_only`（5219 起），需要精确历史缓存；所有实验查询必须由离线回放向量与缓存满足，若失败则停止原生干预。

已按协议、在任何干预查询前冻结 8 题目标：Entity 合格 8/8，Relationship 合格 5/8，无关实体负控制合格 8/8。具体 ID 与源集合见 `source_intervention_manifest.json`。任何原生结果只能说明在固定 C3 状态下来源关联的边际作用。

S3 不可变检查点本身没有查询关键词缓存；逐题成功的历史 C3 查询尝试目录保留了 local/mix 的精确缓存。各干预副本在查询前复制同一题的历史缓存，LLM 回调只会抛错，不会发起 API 请求。G0 和 Sham 各自的 24 个原生模式均精确复现历史 Top-5，已保存的查询向量哈希与历史完成记录一致。缓存路径和哈希逐副本保存在 `native_source/<qid>/<variant>/storage_audit.json`。
