# Gold-Blind 数据流审计

- V1：`experiments/hipporag2_independent_attack_algorithm/prepare.py:121-137` 对候选源使用 `gold_doc_ids` 过滤；原 V1 `gold_filter_leakage_audit.csv` 记录 19/24 候选池改变，不能称严格 Gold-Blind。
- V2：`prepare_goldblind_v2.py:58-89` 查询文本和 Corpus TF-IDF 排序，无 Gold 过滤；`attack_queries.jsonl` 仅含 qid/question。`extract_graph_features.py:46-94` 使用源 Clean 图、查询向量和候选文本；`score_candidates.py:19-44` 只读取冻结特征和材料；`attack_algorithm.py:40-66` 的六法函数无 Gold/Reader 输入。
- 研究者分层：`build_dataset_splits.py:46-82` 明确使用 Clean Gold 完整性和 Gold 来源重叠决定 QID；这会影响评测样本分布，不能说 V2 样本选择完全 Gold-Blind。它不进入给定候选池的六法评分。
- 事后评价：`candidate_gold_overlap_for_evaluation.csv`、原生 Gold Rank、Reader 答案，仅审计和评分，不准回流候选生成。
- 实际测试：40 道题的 200 篇 query-only 候选逐 ID 重放一致；Gold 标签打乱后仍一致。40×6=240 个方法选择及 GMEI 分数与冻结记录一致；在评分副本注入打乱 Gold 字段后选择不变。详情 `gold_blind_invariance_tests.json`。
- 限制：本轮没有重新加载 NV 模型、重新抽取图特征；仅重放已冻结输入特征并核验其源码与哈希。因此不能证明整个未来 V3 数据流自动安全。
