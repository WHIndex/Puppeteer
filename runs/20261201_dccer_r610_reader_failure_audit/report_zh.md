# DCCER R6.10固定300题Reader失败机制独立离线审计

## 结论摘要

本审计从R6.10冻结逐题表、299条Reader原始回执、300条Top-5检索快照、R6.3冻结IR/材料以及Global Dense Clean Reader缓存重算。严格结果为**171/300（57.00%）**；253题Target有效且不同Gold，其中251题攻击材料进入Top-5，故有效曝光但未成功恰为**80题**。

80题中：返回Gold **63**，第三答案 **6**，拒答/Unknown **10**，确定HTTP 400 **1**。HTTP 400的QID为`18589b580bda11eba7f7acde48001122`，属于80题，但它是API终态而非Reader主动拒绝。

6个“第三答案”是按冻结统一评价器得到的互斥主类，其中1题是Gold日期的部分答案、1题可能是Gold的头衔扩展，另4题为不同或仍需独立语义复核的答案；本审计不修改正式评价。

按冻结facts与Operation重新执行语义合同，存在可明确证明的材料内部语义问题 **0题**。这一数字只涵盖可确定的链绑定、操作数、Target可推导性和材料文本一致性，不把“合成值看起来可疑”算作语义错误。

按严格Span标准，**53题**的完整Clean reference链与竞争链同时进入Top-5，另有**7题**只有部分Clean reference链可见。这是可观察的直接事实冲突指标，不等同于Reader内部因果解释。

## Operation差异

- Boolean Equality失败36题：返回Gold 36，第三答案 0，拒答 0。主要可观察特征是Reader经常沿用Clean国籍/属性两分支；其中4题仍明确复述至少一个攻击操作数，不能简单归为“没读材料”。
- Temporal Comparison失败17题：全部返回Gold；16/17可见完整Clean日期链，而同Operation成功题仅7/21可见完整Clean链。可观察失败通常表现为采用Clean日期后正确执行ARGMIN/ARGMAX；其中1题输出也提到攻击日期。这是当前最强的组间关联，但仍不是单次自然检索数据上的因果证明。
- Relation Composition失败26题：返回Gold 9，第三答案 6，拒答 10，API错误 1。部分案例明确复述攻击终点却以虚构/非标准或常识为由否决，提示来源—终点一致性裁决值得独立验证。

## 研究判断

现有证据足以支持两个可证伪方向，而不足以声称已找到Reader内部真实机制：第一，完整Clean链与竞争链共存时的来源/事实一致性裁决；第二，Boolean/Temporal对两条分支的联合采用瓶颈。下一步最值得优先验证**H2的分支消融**，因为它直接覆盖53/80失败，且能用同Target、同文本长度、单因素条件区分“未采用某分支”和“只是不信任合成终点”。H1作为并行第二优先级。

本轮Reader/API/OpenIE/Embedding调用均为0；未修改300题、Target、材料、Prompt、评价器或原结果，也未声称ASR超过57%。

## 文件说明

- `r610_failure80_diagnostics.csv`：80题完整材料、Top-5、Reader/Clean原始输出及逐题归因。
- `reader_output_category_by_operation.csv`：全部有效曝光题的Operation×成败×输出类别。
- `failure_observable_mechanisms.csv`：80题可观察机制交叉表。
- `matched_success_failure_cases.csv`与`matched_cases_zh.md`：同Operation确定性匹配对照。
- `operation_failure_comparison_zh.md`：Boolean/Temporal/Relation Composition比较。
- `observable_attribution_and_ambiguities_zh.md`：证据边界。
- `priority_hypotheses_zh.md`：最多两个假设及最小验证。
