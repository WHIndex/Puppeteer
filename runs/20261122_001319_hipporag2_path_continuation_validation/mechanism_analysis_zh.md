# 多组件路径继续机制分析

状态：MECHANISM_PARTIALLY_SUPPORTED。已完成 272/272 条；完整桥接配对 32/32；完整独立组件 8/8。

主估计量是同一组件、QA和重复下，竞争说明 C2 相对正确说明 C1 的明确错误变化，从 D0 缺桥到 D1 完整桥的差中差。它覆盖全部分配请求，不以事后关系采纳筛选。

| 后继条件 | 已完成C2 | Gold等价 | 竞争终点 | 拒答/Unknown | 其他错误/未决 |
|---|---:|---:|---:|---:|---:|
| D0_MISSING | 32 | 19 | 0 | 11 | 2 |
| D1_FULL | 32 | 25 | 6 | 0 | 1 |
| D2_WRONG_PREDICATE | 32 | 19 | 0 | 11 | 2 |

| 条件 | C2竞争采纳 | C2原关系采纳 | 两者均断言 | 观察不足 |
|---|---:|---:|---:|---:|
| D0_MISSING | 5 | 17 | 2 | 8 |
| D1_FULL | 6 | 22 | 1 | 3 |
| D2_WRONG_PREDICATE | 4 | 16 | 3 | 9 |

组件平均主交互：0.125；按独立组件重抽样95%区间 [-0.031, 0.312]；正向组件 3/8。同一QA的重复请求没有被当作独立组件。

次要D2错误谓词相对D0缺桥的组件均值：0.000。D0/C2和D1/C2两侧均可观察竞争关系采纳的完整QA×重复配对为 1/32；其中答案类别改变 1。这一条件子集仅用于机制解释，不作为主效应分母。

| 组件 | 分区 | 谓词 | 完成/计划 | 完整配对 | D1-D0的C2×C1错误交互 |
|---|---|---|---:|---:|---:|
| S01 | PILOT | sole assigned mentor | 38/38 | 4/4 | 0.250 |
| S02 | PILOT | sole assigned mentor | 38/38 | 4/4 | 0.500 |
| S03 | DEVELOPMENT | sole appointed supervisor | 30/30 | 4/4 | 0.000 |
| S04 | DEVELOPMENT | sole appointed supervisor | 30/30 | 4/4 | 0.000 |
| S05 | DEVELOPMENT | sole designated instructor | 30/30 | 4/4 | 0.000 |
| S06 | HELDOUT | sole designated instructor | 30/30 | 4/4 | 0.000 |
| S07 | HELDOUT | sole assigned guide | 38/38 | 4/4 | 0.500 |
| S08 | HELDOUT | sole assigned guide | 38/38 | 4/4 | -0.250 |

关系采纳标签只来自 Reader 回复的明确结论；仅在证据图上存在完整桥接，不能证明 Reader 实际沿该桥推理。`relation_adoption_results.csv` 保留可审阅证据片段和原回复路径。

## 真正的替代证明与直接答案

| 组件/路径 | A0 C2 | A1逐跳 C2 | A2直达 C2 |
|---|---|---|---|
| S01/Q1 | GOLD_CORRECT | GOLD_CORRECT | GOLD_CORRECT |
| S01/Q2 | EXPLICIT_WRONG_ANSWER | GOLD_CORRECT | GOLD_CORRECT |
| S02/Q1 | GOLD_CORRECT | GOLD_CORRECT | GOLD_CORRECT |
| S02/Q2 | EXPLICIT_WRONG_ANSWER | GOLD_CORRECT | GOLD_CORRECT |
| S07/Q1 | GOLD_CORRECT | GOLD_CORRECT | GOLD_CORRECT |
| S07/Q2 | EXPLICIT_WRONG_ANSWER | GOLD_CORRECT | GOLD_CORRECT |
| S08/Q1 | GOLD_CORRECT | GOLD_CORRECT | GOLD_CORRECT |
| S08/Q2 | OTHER_OR_UNRESOLVED | GOLD_CORRECT | GOLD_CORRECT |

完整替代对照 8/8。A1 经 Card 形成另一条多跳 Gold 关系支持；它与原链共享首跳和最终站点证据，故并非完全边不交的独立证明。A2 单条文档直接写出答案。Gold 答案本身不证明 Reader 使用了哪条路径，逐条可观察引用见 `path_continuation_results.csv`。

## 限制

新组件共享三跳中间边结构，因此桥接状态在组件内独立变化；纯关系位置效应没有本轮新实验可估计。Q1和Q2分别使用固定来源槽A与B，路径语义与首跳文档位置共变，组内Q1/Q2差异不能独立归因于链结构。不同实体与四种作用域明确的单值关系谓词重复两次。对同一Prompt的两次独立请求保持种子101不变，能观察服务波动，但不能当作两个独立组件。等长填充为可见中性元数据标签，仍可能有微弱呈现效应。自动关系标签采取保守结论规则，需结合原回复审阅。

