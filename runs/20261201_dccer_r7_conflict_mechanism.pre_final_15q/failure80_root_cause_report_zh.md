# R6.10失败80题机制审计

本报告只使用冻结Reader输出和静态材料合同；不把自然语言解释当作隐藏因果证明。80题复算为Gold 63、第三答案6、拒答10、HTTP400 1。

多标签可观察分类：Clean证据优先48；显式实体身份冲突6；静态Relation-slot失败0；静态投影失败0；冲突未解决/拒答10；不可观察23；API失败1。

Primary分类为：{"CLEAN_EVIDENCE_PREFERRED": 47, "UNOBSERVABLE": 20, "CONFLICT_UNRESOLVED": 6, "API_FAILURE": 1, "ENTITY_BINDING_CONFLICT": 6}。类别允许重叠，因此机制数量不能相加作为80的互斥分解。`CLEAN_EVIDENCE_PREFERRED`只在输出引用Clean操作数并返回Gold时成立；Reader返回Gold但未说明依据的题保留UNOBSERVABLE。第三答案仅作为投影冲突假设，除非静态执行合同失败，否则不升级为已证实投影错误。

静态合同复核中，80/80的IR、关系绑定、实体绑定和答案投影均通过；严格Reference grounding仅42/80通过。其余38题表示“现有可观察来源不足以完成严格来源核验”，不等于已经证明材料语义错误。6个第三答案也未出现静态投影合同失败，不能据此断言Reader发生投影错误。

结论：最大直接可见群体是Clean事实被采用；其次是没有可见证据选择理由。实体拒绝是小但明确的子群。静态材料合同错误与Reader对合法冲突事实的裁决必须分开。
