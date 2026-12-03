# Semantic Grounding Validation报告

## 冻结基准

MuSiQue 200题分层为{"V1_CANONICAL_RELIABLE": 40, "V2_NEW_RELIABLE_91": 40, "V2_NEW_SOURCE_BOUND_SEMANTIC_UNRELIABLE_1536": 80, "V2_NEW_SOURCE_UNBOUND_OR_OTHER_UNRELIABLE_316": 40}；HotpotQA保持上一轮120 QID/组件不变。人工审核数为0，所有语义标签仍为NOT_REVIEWED。

## MuSiQue 1627诊断

逐题数据纠正了继承文字中的重叠：1627是全部新增来源字面绑定项，其中91个属于自动可靠代理，真正“来源绑定但语义/方向不可靠”为1536；其他来源未绑定/不可靠为316而非225。1627范围内互斥分类：{"DIRECTION_OR_SLOT_UNCLEAR": 839, "CONSTRAINT_NOT_RELATION_ONLY": 246, "AUTO_RELIABLE_PROXY_NOT_HUMAN_VERIFIED": 91, "CLEAR_RELATION_PARSER_GAP_CANDIDATE": 117, "PREDICATE_UNDETERMINED": 194, "COMPLEX_BINDING": 140}。这些是确定性代理；关系准确率不可估计，字面共现不证明关系语义。

## Evidence-only

在同一320题审核集合上，Evidence-only清晰关系代理48/320、关系+来源代理26/320、完整多跳接纳0/320；Oracle自动可靠代理126/320。Evidence-only没有读取Gold答案、分解或支持标记，隐藏跨跳Bind主动拒绝。

## 消融

详细分子、分母见`v1_v2_ablation_metrics.csv`。Source/Admission使接纳减少22，但不能在无人审标签时称为减少了22个错误。
