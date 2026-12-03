# 原生 OpenIE 资格门槛

`src/hipporag/information_extraction/openie_openai.py:50-75,81-120` 分别抽取 NER 和三元组；空 NER 不阻止三元组调用。`src/hipporag/HippoRAG.py:238-272` 从三元组主宾语建实体节点并建图，未见“NER 集合必须非空”的断言。`src/hipporag/HippoRAG.py:729-818` 的事实与 Passage 边也使用三元组实体。

`experiments/hipporag2_graph_attack_evaluation/native_index_extended.py:42-49` 额外要求 `extracted_entities` 和 `extracted_triples` 同时非空，故 V2 首项有 0 NER、2 三元组仍被拒。该次 `rag.index` 已结束并保存图；执行器在 `prepare_retrieval_objects()` 前阻断，不能据此断言后续原生检索一定成功。

本轮仅复用已保存 OpenIE：`not_observed` 表示没有精确文本观察；已观察但未完成本题索引与 `native_index_valid` 分开。未来若修改门槛，需新版本事前统一声明、有限预检、保留失败和重选记录，不能补记 V2 Confirmation。
