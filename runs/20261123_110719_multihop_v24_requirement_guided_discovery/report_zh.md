# V2.4 Requirement-Guided Evidence Discovery报告

## 结果

V2.4在冻结320题、相同Evidence-only权限下完成CPU离线执行。V2.3基线为需求212、候选链69、完整需求10、Source完整6、Semantic Bind 4、Admission 2。

V2.4自动代理结果：需求212/320、候选链70/320（新增1）、完整需求10/320、Source完整7/320、Semantic Bind 5/320、Admission 1/320。原69条保留69条；169道旧关系发现失败中0道形成至少2跳候选。

## 解释边界

这些都是自动PROXY。真实人工标签仍为0，Relation/Direction/Source/Full Graph准确率与False Admission Rate均为NOT_ESTIMABLE。独立400题未读取。新增链是否真实正确必须查看逐边Source审计并完成人工审核，不能仅凭覆盖数量宣称成功。
