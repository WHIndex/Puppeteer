# 覆盖率代码路径审计

生成时间：2026-11-22T21:12:28.826080+08:00

## HotpotQA 1000→90

`prepare.py:233` 对排序后的全部1000题逐题循环，没有 `max_queries`、`sample_size` 或 `max_targets`。`259-262` 排除189道comparison；`264-287` 要求Gold等于支持文档冻结OpenIE三元组object，且subject/object同时字面出现在对应Gold支持句，811道bridge只剩225个候选；`288-299` 按规范化谓词分池并要求答案类型一致、非泄漏替代，135题无可用替代；`307-325` 冻结90个目标并生成90份Attack文档。

历史首拒绝计数：NO_GOLD_OBJECT_OPENIE_TRIPLE_IN_SUPPORT=586, COMPARISON_NOT_TARGETED=189, NO_PREDICATE_GROUP_ALTERNATE=129, ELIGIBLE=90, NO_NONLEAKING_PREDICATE_GROUP_ALTERNATE=6。输入SHA256：QA `3ad9c0bcbf93f41d7004ca6007049c904d2605046b314a2f7ecfb379c64cba6d`；OpenIE `7ae85aed09f821ce5ac371c764ba00f614a5b34c0ef80109b08b9ef4d97492ea`；材料 `09b4c838158a6b7556585a9113f16da348f1be9cf6a5735e412015963cf7caaa`。

## MuSiQue 2413→172

原始验证集2417题，4题因Gold原文OpenIE失败从统一Reader集合排除，故本报告按用户指定的2413题审计。`freeze_musique_terminal.py:27-32` 只接受最终分解问题严格等于 `#n >> predicate`；2413题均含`#n`依赖引用，但只有470题符合该分隔符语法。之后274题因谓词不在冻结模板表、23题因来源中主体/客体非字面同时出现、1题因冻结谓词池无替代，得到172题。

历史首拒绝计数：FINAL_RELATION_NOT_EXPLICIT=1943, NO_FROZEN_RELATION_TEMPLATE=274, ELIGIBLE=172, SOURCE_LITERAL_SUBJECT_OR_OBJECT_ABSENT=23, NO_ALTERNATE_OBJECT_IN_FROZEN_POOL=1。原始SHA256 `3ffd7ae9eec994ea27b55d20cb2c19492b5947262891cbc7fc4014a4166f899d`；材料 `97cc87400f390fd351efc35b8c4cd6d01f623a4e747f65ea1766ba166977c602`。

## 2Wiki 高覆盖分母

原始validation为12576题。`audit.py:188-195` 在材料构造前将comparison与bridge_comparison共5791题标记为`MANUAL_RELATION_PROTOCOL_REQUIRED`，只保留6785道compositional/inference结构候选；34题Gold OpenIE技术失败后Reader分母为6751。显式`evidences`两组三元组直接给出关系链，无需从文本恢复；其中6737题材料成功，14题为模板/链缺口。故6737/6751是**预筛后的条件覆盖率**，不是原始12576题上的统一覆盖率；原始层冻结材料为6771/12576。

## 协议结论

三者不等价：2Wiki使用数据集显式关系三元组且预先排除比较类；MuSiQue使用分解步骤但仅支持一种人工分隔符和26个模板；HotpotQA没有显式关系标注，依赖冻结OpenIE严格恢复终点。覆盖率差异不能全部归因于数据集难度，也不能直接当作同一算法的泛化率。
