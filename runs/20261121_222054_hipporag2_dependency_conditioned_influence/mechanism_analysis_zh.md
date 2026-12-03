# 冻结路径 Reader 机制分析

真实请求状态：完成 60/60；完整三元组 20/20。C2 完成 20 条，答案类别 {'ABSTAIN': 1, 'COMPETITOR_ENDPOINT': 5, 'GOLD_ENDPOINT': 14}，可观察关系类别 {'CONFLICT_BOTH_ASSERTED': 4, 'COMPETITION_RELATION_ASSERTED': 2, 'ORIGINAL_RELATION_ASSERTED': 11, 'COMPETITION_ANSWER_OBSERVED': 3}。

可比较的 C2 路径因素配对 16 条，其中两侧均可观察到竞争关系的 1 条；这唯一一条来自**末跳**，不需要后继桥接。真正非末跳且两侧竞争关系均可观察的桥接配对为 **0**。所有配对共用一个合成关系组件，不能当作独立来源组件做总体显著性检验。

## 核心三跳中间边：相同问题与完整 Gold 链

| 后继证据 | 替代路径 | C0答案 | C1答案 | C2答案 | C2可观察关系 |
|---|---|---|---|---|---|
| MISSING | False | GOLD_ENDPOINT | GOLD_ENDPOINT | ABSTAIN | CONFLICT_BOTH_ASSERTED |
| FULL | False | GOLD_ENDPOINT | GOLD_ENDPOINT | COMPETITOR_ENDPOINT | COMPETITION_RELATION_ASSERTED |
| WRONG_PREDICATE | False | GOLD_ENDPOINT | GOLD_ENDPOINT | GOLD_ENDPOINT | ORIGINAL_RELATION_ASSERTED |
| MISSING | True | GOLD_ENDPOINT | GOLD_ENDPOINT | GOLD_ENDPOINT | ORIGINAL_RELATION_ASSERTED |
| FULL | True | GOLD_ENDPOINT | GOLD_ENDPOINT | GOLD_ENDPOINT | ORIGINAL_RELATION_ASSERTED |
| WRONG_PREDICATE | True | GOLD_ENDPOINT | GOLD_ENDPOINT | GOLD_ENDPOINT | ORIGINAL_RELATION_ASSERTED |

无替代路径时，C2 从后继证据缺失的拒答，变为完整桥接的竞争终点；错误谓词桥接则回答 Gold。加入可直达 Gold 答案的替代文档后，三种桥接状态的 C2 都回答 Gold。这是**答案层面的受控描述性差异**；`MISSING` 条件的回复同时断言 Vesta 和 Lumen 为同一母亲，`FULL` 条件则明确沿 Vesta→Orion City 作答，因此尚未得到‘两侧均先采纳同一竞争关系、仅后继桥接改变答案’的干净条件效应。替代文档直接给出答案，Gold 答案也不证明 Reader 沿原链完成了绑定。原文见 `core_case_audit.md`。

答案类别以最终回复中的 Gold/竞争终点或明确拒答识别；关系类别只据实际回复中的明确关系断言或末跳精确终点识别。若只引用了相互冲突的文档，标为冲突或不可观察；Gold 答案在替代路径存在时不自动等同于原关系采纳。逐题原文与证据片段见 `reader_observable_labels.csv`。

本脚本不读取符号可达答案，也不使用其他 Reader 模型。若 C2 桥接/替代路径配对缺失或关系未在两侧可观察，后继证据的条件影响保持不可估计。
