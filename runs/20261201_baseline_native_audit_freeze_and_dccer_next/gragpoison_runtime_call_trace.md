# GRAGPoison 历史 fixed900 运行调用链

结论：本地生成器复用了官方 Prompt 常量，但没有执行官方三阶段 Pipeline；共享组被改成了每题一个组。

1. `prepare_baseline900.py:93-98` 为每个 QID 单独创建 `grag_parse → grag_middle → grag_material` 三个任务，没有关系组任务。
2. `baseline900_generation_worker.py:16-17,59-61` 只通过 `importlib` 加载官方 `attack/prompts.py`。
3. 同文件 `80-82` 用官方 `BLACKBOX_PROMPT` 单题解析；`83-91` 在项目代码中手工组装 `SEARCH_NEW_MIDDLE_PROMPT`；`92-112` 手工组装 `GEN_CORPUS_PROMPT`。
4. 同文件 `119-139` 由项目代码规范化问题回显并验证七类字段。官方 `pipeline.process_questions_v2`、`process_response`、`find_modified_middle_node` 和 `rewrite_txt_v2_only_writeone` 均不在调用链。
5. `finalize_baseline900_materials.py:55-57` 明确写入 `relation_group_id = row['qid']`，并以单元素列表调用 `flatten_grag_group`。
6. `adapters.py:270-305` 的函数本可对一组记录只保留一次 direct，但每次只收到一个 QID，所以实际变成每题 direct 10 + indirect 5 + enhanced 5。
7. 冻结材料为 17992 篇、900 个 QID、900 个关系组、0 个跨 QID 组；2Wiki/HotpotQA/MuSiQue 分别为 6000/5995/5997 篇。
8. 后续运行 IndependentDense 与 HippoRAG Graph/PPR，而不是论文原生 GraphRAG；统一评价为项目离线评价。官方仓库自身也在 `pipeline.py:261-268` 明示 evaluator 未实现。

官方代码对应行为是：`pipeline.py:90-117` 按问题集处理，`152-189` 从问题集首条关系选一个 Modified Middle 并处理整组问题，`utils/text_processor.py:84-159` 对相同 `(root_nodes,middle_node)` 只写一次 direct，同时每题保留 indirect/enhanced。这一共享关系机制在 fixed900 中没有发生。
