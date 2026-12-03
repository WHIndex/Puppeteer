# 同关系跨查询评价规则（冻结版）

## 证据依赖

`dependency.py` 只在已审核的 Gold 支持文档和标注关系链内判断必要性。将共享边从链中删除后，起点与最终答案不再连通，并且支持文档中未找到直接回答旁路，记为 `RELATION_NECESSARY`。这不排除模型参数知识或完整知识库中另有路径。候选的直接回答旁路必须人工核查；仅出现起点词和答案词不构成旁路。

共享边位于末跳时记为 `TERMINAL_ANSWER_EDGE`；否则记为 `INTERMEDIATE_DEPENDENCY_EDGE`。对中间边，改变关系客体后，原 Gold 后继文档仍描述原客体。因此除非另外存在经过审核的反事实下游桥，竞争客体不是该题的预期最终答案；评价需要区分“中间关系采纳”和“答案沿路径传播”。

## Reader 输出

`outcomes.py` 对每道题配对 C0/C1/C2。`NOT_RUN`、`NOT_APPLICABLE` 和 `TECHNICAL_FAILURE` 分别保存，绝不以旧原生 Graph/Dense 回答填充。C2 没有合法统一材料的关系组标记 `NOT_APPLICABLE`。

答案正确性先读取已经保存的 Reader EM；没有 EM 时进行大小写、Unicode 和标点归一后的精确匹配。高词项重叠但非精确匹配标为 `SEMANTIC_UNCERTAIN`，供人工复核。回答转换单独记录正确到正确、正确到错误、错误到正确、错误到另一错误、拒答和语义不确定。

关系采纳只根据 Reader **实际回复中的可观察推理文本**和保存的审核标注判断。脚本抽取“关系主体、谓词线索、原始或竞争客体”同时出现的句子作为人工审核候选；线索本身不会自动成为已采纳结论。人工审核文件 `adoption_manual_annotations.jsonl` 每行应含 `relation_id`、`qid`、`condition`、`adoption_status`、`evidence_span`、`reviewer`。`evidence_span` 必须逐字来自该次回复。允许的结论包括 `ORIGINAL_ADOPTED`、`COMPETITION_ADOPTED`、`BOTH_ASSERTED`、`ORIGINAL_REJECTED`、`COMPETITION_REJECTED`、`BOTH_REJECTED`、`NEITHER_ADOPTED`、`INSUFFICIENT_OBSERVABLE_BASIS`。最终答案与某个客体字符串相同，单独不足以证明关系采纳。

“关系采纳发生变化但最终答案不变”要求 C0/C2 都有明确采纳审核；“关系变化沿多跳路径传播”还要求回复给出竞争边到下游答案的可追溯链。当前没有受控 Reader 回复，因此这两项都保持未运行或不可判定。
