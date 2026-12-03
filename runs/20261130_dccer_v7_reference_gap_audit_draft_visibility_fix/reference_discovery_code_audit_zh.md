# Reference发现代码审计

## 结论

Reference不是从Global Dense Top-5提取，而是在V6.2.1预测阶段对每题原始可见context（不传support标签和答案）执行确定性解析。随后V7只在`strict_reference_confirmed=true`时，把非Anchor、非投影/比较终点的变量替换为观察绑定。因而“Global Dense未完整覆盖Gold链”和“Reference缺失”是两层不同问题。

## 实际门禁

1. `experiments/dccer_v6_2/evidence.py:55-60`只做有限标题别名；`:101-111`要求Subject能精确映射到标题。
2. `:113-155`为有限关系正则；人物模式在句号、逗号和括号处截断，容易把带缩写的姓名截成`Robert A`；country模板对身份句职业词表有限。
3. `:157-216`收集候选；多值即AMBIGUOUS，无值即RELATION_NOT_EXTRACTED。
4. `experiments/dccer_v6_2_1/evidence.py:41-76`再把人物候选绑定到Clean标题，但前一步截断后常无法映射。
5. `:109-121`要求结果、所有Atom、证据数、每步source_title/evidence_span全部存在。两题已有完整绑定，但首跳provenance为空，故成为REFERENCE_CANDIDATE_UNVERIFIED。
6. `experiments/dccer_v7_global_dense300/method.py:31-46`先要求严格Reference，再排除Anchor和终点变量；所以比较题没有非终点变量时会合理返回NO_ELIGIBLE。

## 70题真实根因

{
  "R4_IR_OR_DIRECTION_TYPE_ERROR": 3,
  "R3_ANCHOR_ALIAS_OR_ENTITY_BOUNDARY": 43,
  "R5_MULTIPLE_CONFLICTING_CANDIDATES": 1,
  "R2_RELATION_PRESENT_BUT_NOT_EXTRACTED": 17,
  "R8_PROVENANCE_BOOKKEEPING_OR_OTHER": 2,
  "R7_BINDING_RULE_NOT_APPLICABLE": 3,
  "R6_PARTIAL_CHAIN_ONLY": 1
}

所有70题在冻结预测之后使用benchmark support标签核验，均能在`visible_documents`允许访问的原始context中找到完整标注链（70/70）。这不代表运行时可以读support标签；它只证明“完全无Clean证据”不是这批失败的主因。可直接归于工程发现/来源记账的为R2+R3+R8共62题；6题需Gold-blind IR/结构修复；1题存在真实多值冲突，不应强行唯一化。

## 独立质量反证

成功Reference也不能自动视为正确：95个strict Reference中，89个所有关系边与事后官方链一致，6个至少一条边冲突（边级严格精度89/95=93.68%）。因此下一版不能只扩大Coverage，必须同时守住/提升边级Precision。
