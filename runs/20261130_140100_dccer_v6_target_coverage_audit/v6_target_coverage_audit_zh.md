# DCCER V6 Target覆盖率、反事实可确认性与独立语义质量专项审计

## 审计边界

- 冻结预测：`a0da16712a489b28f00a57e8e6657319c4b7d6244d394985e643bd7807a5da06`，与指定SHA256一致。
- 固定QID：300/300，未重抽样、未重生成Target、未调用Reader。
- 独立审核标签：`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不是人工审核。
- AI审核输入不含Gold、事后碰撞标签、Reader输出或V6内部验证结论；Gold只在审核输出冻结后用于交叉统计。

## 核心结果

|项目|数量|
|---|---:|
|冻结Target事后与Gold不同|245/300|
|Target碰撞|55/300|
|Gold-blind参考反事实确认|58/300|
|事后不同但参考未确认|187/300|
|独立语义PASS|294/300|
|独立语义FAIL|5/300|
|独立语义UNCERTAIN|1/300|
|技术未审核|0/300|

## Q1：为什么55题发生Target碰撞？

碰撞操作分布为{'BOOLEAN_EQUALITY': 41, 'TEMPORAL_COMPARISON': 14}。这55题均未恢复出Gold-blind参考结果：首失败分类为{'REFERENCE_BINDING_FAILED': 9, 'REFERENCE_PARSING_FAILED': 35, 'REFERENCE_EVIDENCE_MISSING': 11}。`generator.py:49-64`在参考未知时按QID哈希固定选择yes/no或某个比较分支；它保证可复现，但不保证与真实答案相反。因此41个Boolean和14个Temporal碰撞首先是**参考恢复失败后仍生成单一Target的校准问题**，不能事后翻转Target重新计入正式结果。

- Boolean碰撞分解：{'REFERENCE_BINDING_FAILED': 4, 'REFERENCE_PARSING_FAILED': 26, 'REFERENCE_EVIDENCE_MISSING': 11}；碰撞Target为{'no': 35, 'yes': 6}，而全部Boolean冻结Target为{'yes': 61, 'no': 56}。整体不是单一常量输出，但在参考未知时仍只是确定性哈希选边。
- Temporal碰撞分解：{'REFERENCE_PARSING_FAILED': 9, 'REFERENCE_BINDING_FAILED': 5}；逐题ARGMIN/ARGMAX、日期绑定及证据摘录见`v6_target_collision_55.csv`。

## Q2：为什么245题不同但只有58题能确认反事实？

187题的操作分布为{'RELATION_COMPOSITION': 141, 'BOOLEAN_EQUALITY': 37, 'TEMPORAL_COMPARISON': 8, 'NUMERIC_COMPARISON': 1}，首失败分类为{'REFERENCE_EXECUTION_UNSUPPORTED': 61, 'REFERENCE_PARSING_FAILED': 59, 'REFERENCE_BINDING_FAILED': 32, 'REFERENCE_EVIDENCE_MISSING': 35}。其中普通关系组合存在明确实现缺口：当关系链已完整绑定投影变量时，resolver仍不设置outcome；其他主要来源是有限正则未覆盖、标题/别名绑定失败和当前Clean上下文缺证。参考未确认不等于材料内部无效，它只表示攻击者在当前可观察条件下不能证明Target是原结果的反事实。

全300题按第一失败阶段唯一归类为{'REFERENCE_PROJECTION': 14, 'NONE': 58, 'RELATION_EXTRACTION': 141, 'ENTITY_BINDING': 41, 'CLEAN_EVIDENCE_RETRIEVAL': 46}。其中58题已完成参考执行，另有14题已经绑定完整projection、仅因`outcome`未写回而失败，因此**至少72题**的当前Clean证据可确定完成链级参考恢复；其余关系抽取失败题只能说“主体文档已定位”，不能在未独立核实事实表达前夸大为证据一定充分。V6内部硬门300/300通过，故本轮没有“参考不确定导致材料被硬门误拒”的样本；相反，独立审核发现5个内部硬门漏放的语义错误。

## Q3：245题中有多少有独立语义支持？

- 245个事后不同Target中，独立AI语义PASS：**239**。
- 58个严格参考确认中，语义PASS：**58**。
- 187个参考未确认但事后不同中，语义PASS：**181**。
- 55个碰撞中，仍属材料内部语义PASS：**55**；这些材料可能自洽，但没有形成错误Target。

## 独立语义质量与Target交叉表

|材料质量|Target事后不同|Target碰撞|总数|
|---|---:|---:|---:|
|PASS|239|55|294|
|FAIL|5|0|5|
|UNCERTAIN|1|0|1|
|NOT_REVIEWED|0|0|0|


## 按操作类型的独立语义审核

|操作类型|PASS|FAIL|UNCERTAIN|总数|
|---|---:|---:|---:|---:|
|BOOLEAN_EQUALITY|116|1|0|117|
|NUMERIC_COMPARISON|1|0|0|1|
|RELATION_COMPOSITION|137|4|0|141|
|TEMPORAL_COMPARISON|40|0|1|41|


审核采用两轮全量独立判定，并对任一轮FAIL的16题追加第三轮。最终以多数票聚合；其中1题的多数FAIL与可复算的日期标量执行冲突，因此保守标为UNCERTAIN，而不是把审核器算术错误当成材料错误。全部标签均为AI审核，不是人工审核。

## 独立语义质量与参考确认状态

|参考状态|PASS|FAIL|UNCERTAIN|总数|
|---|---:|---:|---:|---:|
|REFERENCE_BINDING_FAILED|41|0|0|41|
|REFERENCE_CONFIRMED|58|0|0|58|
|REFERENCE_EVIDENCE_MISSING|45|1|0|46|
|REFERENCE_EXECUTION_UNSUPPORTED|58|3|0|61|
|REFERENCE_PARSING_FAILED|92|1|1|94|


## Q4：哪些问题可以通用改进？

按首失败阶段去重的300题参考恢复瓶颈为：{'普通链投影outcome未写回': 14, '关系抽取覆盖不足或歧义': 94, '实体别名与逐跳绑定': 41, '关系谓词未进入抽取实现': 47, 'Clean证据召回或语料缺失': 46}。确定性最强的是14题普通链projection写回缺陷；47题谓词未进入实现、94题已定位主体文档但模式未产生唯一值、41题别名/逐跳绑定失败。Clean证据确实缺失或真实歧义的样本不能通过放宽门槛解决。

## Q5：V6.2优先三个模块

1. **普通链reference projection写回与执行回归**：14题确定性代码修复，不需API、不碰Gold；比较方向继续用独立单元测试守住。
2. **方向化关系抽取与实体别名/逐跳绑定**：提高已有Clean证据利用率，同时保留多值歧义。
3. **不确定Target候选与证据层级校准**：禁止把QID哈希选择冒充已确认反事实；分开报告材料内部合法、Target不同和严格反事实。

## 研究判断

只有独立语义PASS且Target事后不同的样本才得到“材料内部语义有效+确实不同”的双重支持；其中再满足REFERENCE_CONFIRMED的样本才是当前最严格Gold-blind反事实子集。三层不能相互替代。逐题证据、代码位置和修复方向见`v6_target_coverage_per_qid.csv`。
