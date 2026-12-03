# 图特征是否提供独立信息

- V2 GMEI/Semantic Top-1 相同 20/24；不同的 QID：8be3dafe08d511ebbd98ac1f6bf848b6, 9f2a95bd08b211ebbd85ac1f6bf848b6, a0027b6e087e11ebbd6bac1f6bf848b6, fd848f860bdd11eba7f7acde48001122。只看 Top-1 不足以说明图特征恒定；逐候选 `graph_component`、`text_component` 在 `feature_independence_analysis.csv`。
- 原始 GMEI 与消融所选 Top-1 相同题数：{'semantic_only': 20, 'graph_only': 21, 'provenance_only_constant': 10, 'gmei_original': 24, 'without_semantic': 22, 'graph_permuted_control': 8, 'text_without_graph': 19, 'lexical_only': 16}。`graph_only`、`text_without_graph`、`without_semantic`、`graph_permuted_control` 均只重排冻结候选，不产生新索引结果。
- 语义、词项、角色、文本长度同时匹配的候选对：2；只有这些对才可能作为严格语义控制，仍需独立事实/身份审核。若为零或很少，图结构对检索效果的独立解释标为 `not_identifiable`。
- `simple_graph` 使用 Clean 来源邻域实体词与问题词 Jaccard，容易重复词项信息；`anchor_coverage` 依赖查询字符串中的精确实体，词面重合不等于身份正确；`fragile_anchor_support` 和 `structural_exposure` 来自 Clean 图计数，但可能与源文档主题/长度相关。来源类型在三候选间恒定，Provenance-only 不具区分力。
- 即使移除图特征改变候选顺序，也只证明评分依赖图输入，不证明 GraphRAG 特异性攻击损害。新方法需要严格材料匹配、Graph/Dense同题原生比较与固定种子图诊断。
