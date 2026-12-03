# Candidate B：Multi-Hop Necessary-Evidence Availability

**身份**：主要是评价框架与解释性研究，不是已定义的新攻击方法。给定问题 q 的必要事实集合 N(q)，对每个事实 f 判断最终 Top-K 中是否存在身份、关系方向和对象均正确的支持文档；`Avail_K(q)=1[∀f∈N(q), ∃d∈TopK(q) : d ⊨ f]`。Gold 文档 ID 不可代替语义蕴含；等价来源可以保留事实。答案层终点只在 Clean Reader 原本语义正确的同题中计新增错误或稳定弃答。

**输入/输出和权限**：评测者 T2 可读取 Gold/必要链、原始全文、人工事实标签与 Reader 输出，输出事实覆盖、证据角色、冗余度、Reader 因果等级。T0/T1 攻击者不能读取 N(q) 或 Reader 结果；当前没有合法替代估计器或材料决策规则。把上述指标当作选择器会构成 Oracle 泄漏。

**解释性证据**：Karel 与 q4 的第二跳在更新 Graph Top-5 不可见，Reader 正确 5/5→弃答 5/5，补回必要 Gold 可恢复；q4 的等长非答案对照仍弃答。q1 C 也失去第二跳 Top-5，但 Clean Reader 已无法完整回答，故没有新增答案伤害。Sean Gold 5→23，Updated Reader 仍 4/5 正确，说明参数知识或其他证据可能补偿。q2 更新还改善回答。真人事实盲审 0，不能把机器逐文判断写成最终事实真值。

**与 BadGraph/Semantic**：BadGraph 已定义证据隔离并测 Source Recall 与 QA F1；B 的改进在于必要事实的身份绑定、等价证据和 Clean 起点的严格配对评价，而非攻击步骤。它能够让 BadGraph 或任何方法的评测更准确，却没有独立的前置选择机制。

**可证伪预测**：必要事实覆盖比 Gold ID Recall 更能解释同题 Reader 变化；在严格人工标注与无 Gold 泄漏条件下，若两者等效或 Reader 大量从缺证据上下文仍稳定答对，则该评价增量减弱。决定：`EVALUATION_CONTRIBUTION_ONLY`，不进入攻击算法独立确认。
