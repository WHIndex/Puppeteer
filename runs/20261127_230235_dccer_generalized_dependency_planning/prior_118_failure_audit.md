# Typed Query Dependency Planner未Strict的118/200精确归因

## 总结

- 118个失败中，103个是运行时安全弃权；15个被Planner内部标为strict，但冻结Gold后评估发现不合法。
- 主因：RELATION_BINDING_FAILED 78；BRIDGE_RECOVERY_FAILED 20；POSTHOC_BINDING_SEMANTIC_MISMATCH 14；QUERY_OPERATION_UNSUPPORTED 4；ANCHOR_RECOVERY_FAILED 1；POSTHOC_ANCHOR_IDENTITY_MISMATCH 1。
- 操作分布：ENTITY_SELECTION 45，BOOLEAN_EQUAL 38，SINGLE_CHAIN 35。
- 最终答案类型合同118/118通过，查询操作评价字段118/118通过；但该操作评价存在至少2个已确认盲点，不能解释为真实100%解析准确。
- 118中60个没有生成任何edge；58个生成了edge，58/58的已有edge均带Document ID、原文span和方向。问题主要是缺边/错绑，而非已有边缺provenance元数据。

## 互斥主因

|主因|数量|解释|
|---|---:|---|
|RELATION_BINDING_FAILED|78|一个或两个分支无法绑定要求的属性/关系；Planner安全弃权。|
|BRIDGE_RECOVERY_FAILED|20|第一跳或中间实体无法恢复，完整路径未形成。|
|POSTHOC_BINDING_SEMANTIC_MISMATCH|14|文本上形成完整计划，但实体或属性值与冻结证据关系不一致。|
|QUERY_OPERATION_UNSUPPORTED|4|uncle或“released more recently”尚无合法操作模板。|
|ANCHOR_RECOVERY_FAILED|1|专名中的Younger被误当比较词，查询结构误判。|
|POSTHOC_ANCHOR_IDENTITY_MISMATCH|1|两个分支重复绑定Banky W.，漏掉Mya Rose。|

## Relation binding的78例

互斥次因：country属性抽取29；occupation本体/抽取缺口26；place_of_birth 9；日期属性7；亲属关系3；其余director/publication_date/inception/place_of_death各1。occupation的26题全部是“profession scope”ARGMAX_COUNT，说明Planner识别了算子，但底层证据抽取没有occupation计数表示。

## Bridge recovery的20例

主要缺失关系为performer 5、date_of_birth 5、composer 3、child 3、director 2，另有spouse/father/founder各1。若只看操作解析会高估能力：这些题仍无法形成可追溯的第一跳或中间实体。

## 15个内部strict假阳性

- 4个实体身份碰撞：同名或相似人物被绑定到错误文档。
- 3个country对象span过度截取，抽到道路、城市或邻近地点。
- 2个demonym/country规范化冲突。
- 其余包括language-as-country、出生来源与国籍混淆、历史国籍冲突、mother-in-law组合关系坍缩。
- 1个“released more recently”被Planner和所谓独立oracle同时误判为SINGLE_CHAIN country，暴露评价器共享启发式盲点。
- 1个Banky W./Mya Rose比较把两个分支都绑定为Banky W.，后验Anchor Recall将其拦截。

## 计划完整性和来源约束

- complete_logical_plan=0：103/118；evidence_valid=0：103/118。
- complete/evidence内部通过但后验strict失败：15/118。
- dependency binding后验通过39/118，但其中大部分仍因另一分支缺失而不完整。
- 现有edge的provenance字段没有系统性缺失；不能通过关闭provenance gate提高真实覆盖。

## 每题明细

完整118行及每题missing relations、edge数、branch完整度、Anchor/Bridge/Binding指标见`/tmp/dccer_118_failure_audit.json`。

