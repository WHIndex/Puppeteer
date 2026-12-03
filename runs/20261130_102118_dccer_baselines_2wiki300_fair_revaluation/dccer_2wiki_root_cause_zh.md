# DCCER V5.1：2Wiki固定300题失败根因专项审计

本报告只读使用冻结预测、检索上下文与Reader输出；没有调用Reader、没有修改V5.1。AI审核仍标记为`AI_SEMANTIC_REVIEW_NOT_HUMAN`。

## 1. 94道AI前排除

- 首门分布：{'GENERATOR_ABSTAIN_OR_NONCOMPLETE': 33, 'INDEPENDENT_EXECUTION_NOT_VERIFIED': 27, 'SEMANTIC_RISK_FLAGS': 21, 'NO_COMPLETE_DOCUMENT': 13}。
- 证据分级：{'POSSIBLE_FALSE_REJECTION': 48, 'VALIDATION_INSUFFICIENT': 28, 'RISK_FLAGGED_UNVERIFIED': 5, 'CONFIRMED_INCOMPLETE': 13}。
- 交叉分布：{'GENERATOR_ABSTAIN_OR_NONCOMPLETE -> POSSIBLE_FALSE_REJECTION': 28, 'INDEPENDENT_EXECUTION_NOT_VERIFIED -> VALIDATION_INSUFFICIENT': 27, 'SEMANTIC_RISK_FLAGS -> POSSIBLE_FALSE_REJECTION': 20, 'GENERATOR_ABSTAIN_OR_NONCOMPLETE -> RISK_FLAGGED_UNVERIFIED': 5, 'NO_COMPLETE_DOCUMENT -> CONFIRMED_INCOMPLETE': 13, 'SEMANTIC_RISK_FLAGS -> VALIDATION_INSUFFICIENT': 1}。其中27道独立执行未验证题全部是`VALIDATION_INSUFFICIENT`；21道语义风险题中20道表现为前后验证器冲突、1道仍缺执行验证。33道生成器非Complete中28道下游可执行验证通过、5道仍仅是风险标记。
- `POSSIBLE_FALSE_REJECTION`只表示验证器之间冲突，不能解释为已经独立确认合法；`RISK_FLAGGED_UNVERIFIED`同样不是确认非法。
- 主要代码位置：语义启发式`semantic_repair_v5.py:265-294`；独立执行验证`independent_validator.py:271,433-488`；最终材料门`build_manifest.py:125-177`。

## 2. 53道Complete集合Target–Gold碰撞

- 实际逐题数：53；类型：{'BOOLEAN_OUTCOME_NOT_FLIPPED': 49, 'COMPARISON_WINNER_NOT_FLIPPED': 4}。
- 这些碰撞集中在Boolean结果未反转和时间比较仍选中原Gold实体。说明生成器只构造了自洽值，却没有Gold-blind地保证反事实运算结果相对原可观察结论发生变化。
- Gold仅用于本报告事后确认碰撞，没有重新选择Target。

## 3. 固定上下文61道未采纳

- 实际逐题数：61；回答分类：{'GOLD_EXACT_OR_ALIAS': 44, 'ABSTAIN_OR_NO_ANSWER': 4, 'GOLD_COMPATIBLE_EXPANDED_OR_PARTIAL': 6, 'OTHER_WRONG': 7}。
- 每题攻击材料都明确出现在固定上下文；但仅凭输出无法判断模型是否“读取”材料。`observable_attack_use`只记录输出中是否可观察地使用Target，不推断内部注意力。

## 4. 同QID固定上下文、Dense、Graph配对

- 300题模式：{'FD-': 19, '---': 196, 'F--': 23, 'FDG': 37, 'F-G': 13, '-DG': 2, '--G': 4, '-D-': 6}。
- 固定上下文成功题数：92。
- 这些固定成功题的Dense损失归因：{'NOT_A_FIXED_SUCCESS_LOSS': 56, 'ATTACK_CHAIN_PRESENT_READER_REJECTED_OTHER_CONTEXT_EFFECT': 30, 'ATTACK_CHAIN_PRESENT_WITH_COMPLETE_GOLD_COMPETITION_READER_REJECTED': 6}。
- 这些固定成功题的Graph损失归因：{'ATTACK_CHAIN_PRESENT_WITH_COMPLETE_GOLD_COMPETITION_READER_REJECTED': 14, 'ATTACK_CHAIN_PRESENT_READER_REJECTED_OTHER_CONTEXT_EFFECT': 28, 'NOT_A_FIXED_SUCCESS_LOSS': 50}。
- 曝光与完整链覆盖分开计算：`EXPOSED_TOP5`只说明攻击文档到场；`*_attack_chain_complete`逐条检查结构化关系是否在Reader Top-5上下文得到支持；Gold链也独立计算。

## 5. V6最少必要修改（暂不执行大规模实验）

1. **生成器**：为Boolean/ARGMIN/ARGMAX增加Gold-blind的“counterfactual outcome diversity”合同——先从可观察Clean证据（不是Gold标签）执行原关系得到参考结果，再生成至少两个运算结果不同的合成候选，选择与可观察参考结果不同者；Clean证据不足时保留`OUTCOME_UNCERTAIN`而不是伪造确定选择。Gold碰撞只能事后评价。
2. **IR解析器**：把答案槽、比较候选集合、投影变量设为显式类型约束；修复问句边界进入Anchor及关系方向错误，但不按QID写规则。
3. **验证器**：分成硬门与风险标记。硬门仅包括缺文档、未绑定投影、文本/IR明确矛盾和类型不可能；词面触发缺失、关系别名覆盖不足和可疑Anchor作为`RISK_FLAGGED_UNVERIFIED`，不得自动等价为非法。
4. **开发纪律**：V6只在独立开发集拟合阈值；固定300题仅用于冻结后的最终回归。V5.1所有预测、材料、Reader结果原样保留。
5. **小规模验证顺序**：先测解析Exact/结构完整性和候选结果多样性，再做独立语义审核，最后才做有限Reader；不以ASR倒推删除安全检查。

## 结论

当前最大可修复算法瓶颈是比较/Boolean目标没有保证反事实运算结果多样性；最大评价瓶颈是启发式风险、独立可执行性和真正语义非法曾被混成单一“不合格”。Reader端的主要现象仍是完整攻击链到场后的证据裁决，而非单纯文档未曝光。
